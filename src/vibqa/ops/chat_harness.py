"""Headless (`CREATE_NO_WINDOW`) streaming chat adapter for `agy`, `claude`, and `codex`.

Connects the `:8770` `#ops` Command Page and Global Chat Drawer directly to persistent Lead
conversations across all three harnesses with priority human turn queueing, mid-turn interruption,
and read-only background worker transcript peeking.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from queue import Empty, Queue
from typing import Any, TextIO

from vibqa.ops.agy_chat import AgyTurn
from vibqa.ops.codex_chat import CodexTurn
from vibqa.ops.store import OpsStore
from vibqa.runners.common import kill_process_tree

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_AGY_FIXED_SLUGS: dict[str, str] = {
    "orchestrator (carbon)": "gemini-pro-orchestrator",
    "gemini-pro-orchestrator": "gemini-pro-orchestrator",
    "orchestrator (neon)": "gemini-pro-orchestrator-neon",
    "gemini-pro-orchestrator-neon": "gemini-pro-orchestrator-neon",
}

_AGY_TIERED_FAMILIES: tuple[tuple[tuple[str, ...], str, tuple[str, ...]], ...] = (
    (("gemini carbon", "gemini-4-carbon"), "gemini-4-carbon", ("low", "medium", "high")),
    (("gemini neon", "gemini-4-neon"), "gemini-4-neon", ("low", "medium", "high", "xhigh")),
    (("gemini helium", "gemini-helium"), "gemini-helium", ("low", "medium", "high", "xhigh")),
    (("gemini hydrogen", "gemini-4-hydrogen"), "gemini-4-hydrogen", ("low", "medium", "high", "xhigh")),
    (("claude opus 5.5", "claude-opus-5-5"), "claude-opus-5-5", ("low", "medium", "high")),
    (("claude sonnet 5.5", "claude-sonnet-5-5"), "claude-sonnet-5-5", ("low", "medium", "high")),
)


def resolve_agy_model_slug(model: str, effort: str = "") -> tuple[str, str]:
    """Normalize an Antigravity UI display name or slug + effort into a valid `agy models` slug."""
    raw = str(model or "").strip()
    low = raw.lower()
    eff = str(effort or "").strip().lower()

    if low in _AGY_FIXED_SLUGS:
        return _AGY_FIXED_SLUGS[low], ""

    for prefixes, slug_base, allowed_efforts in _AGY_TIERED_FAMILIES:
        if any(low.startswith(p) for p in prefixes):
            # Extract embedded tier if effort wasn't explicitly overridden, otherwise honor effort dropdown
            embedded = ""
            for cand in ("xhigh", "high", "medium", "low"):
                if f"({cand})" in low or low.endswith(f"-{cand}"):
                    embedded = cand
                    break
            target_eff = eff or embedded or "high"
            if target_eff not in allowed_efforts:
                target_eff = allowed_efforts[-1]
            return f"{slug_base}-{target_eff}", ""

    return raw, eff


def _default_extra_dirs() -> list[str]:
    candidates = [
        Path(r"E:\ViblivionQA"),
        Path(r"C:\Users\mschon\repos\viblivion"),
    ]
    return [str(p) for p in candidates if p.is_dir()]


_CLI_LOCK = threading.Lock()
_CLI_CACHE: tuple[tuple[str | None, ...], float, dict[str, str | None]] | None = None


def discover_cli_binaries() -> dict[str, str | None]:
    global _CLI_CACHE
    key = tuple(os.getenv(name) for name in (
        "PATH", "MULTI_AGENT_BRIDGE_ANTIGRAVITY_BIN", "MULTI_AGENT_BRIDGE_CODEX_BIN"
    ))
    with _CLI_LOCK:
        if _CLI_CACHE is None or _CLI_CACHE[0] != key or time.monotonic() >= _CLI_CACHE[1]:
            _CLI_CACHE = key, time.monotonic() + 30.0, _find_cli_binaries()
        return _CLI_CACHE[2].copy()


def _find_cli_binaries() -> dict[str, str | None]:
    agy = (
        os.environ.get("MULTI_AGENT_BRIDGE_ANTIGRAVITY_BIN")
        or shutil.which("agy")
        or str(Path.home() / ".gemini" / "bin" / "agy.exe")
    )
    if agy and not Path(agy).is_file() and not shutil.which(agy):
        agy = None
    return {
        "agy": agy,
        "claude": shutil.which("claude"),
        "codex": os.environ.get("MULTI_AGENT_BRIDGE_CODEX_BIN") or shutil.which("codex"),
    }


_FLUSH_INTERVAL = 0.12


@dataclass
class _StreamDelta:
    # Text and thoughts are append-only lists of chunks within one reply.
    sent_text_len: int = 0
    sent_thoughts_len: int = 0
    sent_tools_json: str = "[]"
    sent_usage_json: str = "{}"

    def changes(self, output: dict[str, Any]) -> dict[str, Any]:
        changed = {}
        text, thoughts = output["acc_text"], output["acc_thoughts"]
        if len(text) != self.sent_text_len:
            changed["content"] = "".join(text)
            self.sent_text_len = len(text)
        if len(thoughts) != self.sent_thoughts_len:
            changed["thoughts"] = "".join(thoughts)
            self.sent_thoughts_len = len(thoughts)
        tools_json = json.dumps(output["tool_calls"], ensure_ascii=False)
        usage_json = json.dumps(output["usage"], ensure_ascii=False)
        if tools_json != self.sent_tools_json:
            changed["tool_calls"] = output["tool_calls"]
            self.sent_tools_json = tools_json
        if usage_json != self.sent_usage_json:
            changed["usage"] = output["usage"]
            self.sent_usage_json = usage_json
        return changed


@dataclass
class _ClaudeActivity:
    """Claude can finish a response while a Monitor keeps the CLI alive."""

    awaiting_initial: str | None = None
    background: set[str] = field(default_factory=set)
    between_replies: bool = False
    queued_id: int | None = None
    close_at: float | None = None
    streamed_text: bool = False

    def append_text(self, parts: list[str], text: str, *, delta: bool) -> None:
        # The CLI repeats a streamed block in a final assistant snapshot.
        if not text or (not delta and self.streamed_text):
            return
        if parts and not self.streamed_text:
            # Separate updates, never individual tokens. Count existing line breaks
            # even when Claude split them across the last two deltas.
            tail = "".join(part[-2:] for part in parts[-2:])
            breaks = len(tail) - len(tail.rstrip("\n")) + len(text) - len(text.lstrip("\n"))
            if breaks < 2:
                parts.append("\n" * (2 - breaks))
        parts.append(text)
        self.streamed_text = delta

    def observe(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "result":
            self.between_replies = True
            self.streamed_text = False
        elif kind in ("assistant", "stream_event"):
            self.between_replies = False
            if kind == "stream_event" and (event.get("event") or {}).get("type") in (
                "message_start",
                "content_block_start",
            ):
                self.streamed_text = False
        elif kind == "system":
            subtype = event.get("subtype")
            if subtype == "background_tasks_changed":
                self.background = {t["task_id"] for t in event.get("tasks") or () if t.get("task_id")}
            elif subtype == "task_started" and event.get("is_backgrounded") and event.get("task_id"):
                self.background.add(event["task_id"])
            elif subtype == "task_notification":
                self.background.discard(event.get("task_id"))
            elif subtype == "status" and event.get("status") == "requesting":
                self.between_replies = False
        if self.background or not self.between_replies:
            self.close_at = None
        elif kind == "system" and event.get("subtype") in ("task_notification", "background_tasks_changed"):
            # The final task notification can trigger another request (and a new monitor).
            self.close_at = time.monotonic() + 1.0


@dataclass
class _Turn:
    reply_id: int
    continuation_id: int | None = None
    stopped: bool = False
    closing: bool = False
    pending: dict[int, dict[str, Any]] = field(default_factory=dict)
    sending: dict[str, int] = field(default_factory=dict)
    events: Queue[str | None] = field(default_factory=Queue)


class LeadChatCoordinator:
    """Reserve a lead before spawning. Only its turn thread writes to the native session."""

    def __init__(
        self,
        store: OpsStore,
        *,
        workdir: Path,
        auto_drain_queued: bool = True,
        steer_peers: bool = False,
        agy_acp: bool = False,
    ) -> None:
        self.steer_peers = steer_peers
        self.steerable = {"claude", "codex"}
        if agy_acp:
            self.steerable.add("agy")
        self.store = store
        self.workdir = Path(workdir).resolve()
        self._lock = threading.RLock()
        self._turns: dict[str, _Turn] = {}
        self.reconcile_orphaned_turns(drain_queued=auto_drain_queued)

    def idle(self) -> bool:
        # A finishing turn can start its queued successor under this same lock.
        with self._lock:
            return not self._turns

    def reconcile_orphaned_turns(self, *, drain_queued: bool = True) -> list[str]:
        """Replay only unsent inputs after restart. A lost acknowledgement is ambiguous."""
        cleaned: list[str] = []
        with self._lock:
            for lead in self.store.list_chat_leads():
                lid = lead["lead_id"]
                if lid in self._turns:
                    continue
                for msg in self.store.unfinished_chat_messages(lid):
                    if msg["status"] == "streaming":
                        note = "\n\n_(Interrupted by chat service restart)_"
                        body = (str(msg.get("content") or "").rstrip() + note).strip()
                        self.store.update_chat_message(msg["id"], content=body, status="interrupted")
                    else:
                        if msg["delivery"] == "pending":
                            self.store.update_chat_message(msg["id"], status="queued", delivery="")
                        else:
                            self.store.update_chat_message(msg["id"], delivery="unconfirmed")
                if lead["status"] == "running":
                    cleaned.append(lid)
                    self.store.update_chat_lead(lid, status="idle", active_turn_id=None)
                if drain_queued and (msg := self.store.pop_next_queued_user_message(lid)):
                    self._start(lid, msg)
        return cleaned

    def _start(self, lead_id: str, user: dict[str, Any]) -> dict[str, Any]:
        reply = self.store.add_chat_message(lead_id=lead_id, role="assistant", status="streaming")
        turn = self._turns[lead_id] = _Turn(reply["id"])
        lead = self.store.update_chat_lead(
            lead_id, status="running", active_turn_id=reply["id"], last_error=""
        )
        threading.Thread(
            target=self._run_turn,
            args=(lead, user, turn),
            daemon=True,
            name=f"ops-chat-{lead_id}",
        ).start()
        return {"queued": False, "user_message": user, "assistant_message": reply, "lead": lead}

    def send_user_message(
        self,
        lead_id: str,
        text: str,
        *,
        context: dict[str, Any] | None = None,
        model: str | None = None,
        effort: str | None = None,
        delivery: str = "auto",
        expected_turn_id: int | None = None,
    ) -> dict[str, Any]:
        clean = str(text or "").strip()
        if not clean:
            raise ValueError("Message text must not be empty")
        with self._lock:
            lead = self.store.get_chat_lead(lead_id)
            if lead is None:
                raise KeyError(f"Unknown lead_id: {lead_id!r}")
            turn = self._turns.get(lead_id)
            peer = (context or {}).get("peer_from")
            status = "done"
            if delivery == "force":
                if peer or lead["harness"] != "agy":
                    raise ValueError("Only an operator can force send to Antigravity")
                if not turn or turn.closing or turn.stopped or turn.reply_id != expected_turn_id:
                    raise ValueError("The active task changed. Review the chat before sending again.")
                status = "priority"
            elif turn:
                live = (
                    delivery == "auto"
                    and (not peer or self.steer_peers)
                    and not turn.closing
                    and not turn.stopped
                    and lead["harness"] in self.steerable
                )
                status = "pending" if live else "queued"
            if model or effort:
                lead = self.store.update_chat_lead(
                    lead_id, model=model or lead["model"], effort=effort or lead["effort"]
                )
            user = self.store.add_chat_message(
                lead_id=lead_id,
                role="user",
                content=clean,
                context=context or {},
                status="queued" if status in ("priority", "queued") else "done",
                delivery=status if status in ("priority", "pending") else "",
            )
            if not turn:
                return self._start(lead_id, user)
            if status == "pending":
                turn.pending[user["id"]] = user
                turn.events.put("")  # Wake the reader even if a tool is silent.
            elif status == "queued" and lead["harness"] == "claude":
                turn.events.put("")  # A live Monitor can be waiting for its next input.
            elif status == "priority":
                turn.stopped = True
                turn.events.put("")
            return {"queued": status in ("queued", "priority"), "user_message": user, "lead": lead}

    def steer_queued(self, lead_id: str, *, message_id: int, expected_turn_id: int) -> dict[str, Any]:
        """Move one unsent message into this turn without creating a second user row."""
        with self._lock:
            lead = self.store.get_chat_lead(lead_id)
            turn = self._turns.get(lead_id)
            if not lead or lead["harness"] not in self.steerable:
                raise ValueError("Live steering is unavailable for this lead.")
            if not turn or turn.closing or turn.stopped or turn.reply_id != expected_turn_id:
                raise ValueError("The active task changed. Review the chat before steering.")
            user = self.store.take_queued_for_steer(lead_id, message_id)
            turn.pending[message_id] = user
            turn.events.put("")
            return {"queued": False, "user_message": user, "lead": lead}

    def interrupt(self, lead_id: str, *, expected_turn_id: int | None = None) -> dict[str, Any]:
        with self._lock:
            turn = self._turns.get(lead_id)
            if (
                not turn
                or turn.stopped
                or (turn.closing and lead_id != "claude-lead")
                or (expected_turn_id is not None and expected_turn_id != turn.reply_id)
            ):
                return {"interrupted": False, "lead_id": lead_id}
            turn.stopped = True
            turn.events.put("")
            return {"interrupted": True, "lead_id": lead_id}

    def reset_session(self, lead_id: str) -> dict[str, Any]:
        with self._lock:
            if lead_id in self._turns:
                raise ValueError("Stop the active task before starting a new session.")
            lead = self.store.update_chat_lead(
                lead_id, native_session_id="", status="idle", active_turn_id=None, last_error=""
            )
            self.store.add_chat_message(
                lead_id=lead_id, role="system", content="Started a fresh Lead conversation thread."
            )
            return lead

    def _run_turn(self, lead: dict[str, Any], user: dict[str, Any], turn: _Turn) -> None:
        lid = lead["lead_id"]
        output: dict[str, Any] = {"acc_text": [], "acc_thoughts": [], "tool_calls": [], "usage": {}}
        error = ""
        try:
            if not turn.stopped:
                self._stream(lead, user, turn, output)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
        with self._lock:
            for mid in turn.pending:
                self.store.update_chat_message(
                    mid, status="interrupted" if turn.stopped else "queued", delivery=""
                )
            for mid in turn.sending.values():
                self.store.update_chat_message(mid, delivery="unconfirmed")
            body = "".join(output["acc_text"]).strip()
            if turn.stopped:
                status = "interrupted"
                body = body or "_(Interrupted by operator)_"
            elif error:
                status = "error"
                body = f"{body}\n\n{error}".strip()
                self.store.update_chat_lead(lid, last_error=error[:240])
            else:
                status = "done"
                body = body or "_(Completed with no text output)_"
            self.store.update_chat_message(
                turn.continuation_id or turn.reply_id,
                content=body,
                thoughts="".join(output["acc_thoughts"]),
                tool_calls=output["tool_calls"],
                usage=output["usage"],
                status=status,
            )
            del self._turns[lid]
            if next_user := self.store.pop_next_queued_user_message(lid):
                self._start(lid, next_user)
            else:
                self.store.update_chat_lead(lid, status="idle", active_turn_id=None)

    def _format_prompt_with_context(self, user_msg: dict[str, Any]) -> str:
        ctx = user_msg.get("context") or {}
        text = str(user_msg.get("content") or "")
        if not ctx:
            return text
        ctx_line = json.dumps(ctx, ensure_ascii=False, separators=(", ", ": "))
        return f"[WebUI Active Context: {ctx_line}]\n\n{text}"

    def _send_pending(self, turn: _Turn, pipe: TextIO, provider: CodexTurn | AgyTurn | None) -> None:
        if isinstance(provider, CodexTurn) and not provider.turn_id:
            return
        if isinstance(provider, AgyTurn) and not provider.ready:
            return
        while True:
            with self._lock:
                if turn.stopped or turn.closing or not turn.pending:
                    return
                mid = next(iter(turn.pending))
                key = str(uuid.uuid4())
                self.store.update_chat_message(mid, delivery="sending")
                turn.sending[key] = mid
                prompt = self._format_prompt_with_context(turn.pending.pop(mid))
            if provider:
                provider.steer(key, prompt)
            else:
                message = {"type": "user", "uuid": key, "message": {"role": "user", "content": prompt}}
                pipe.write(json.dumps(message) + "\n")
                pipe.flush()

    def _claude_input(
        self, lid: str, turn: _Turn, pipe: TextIO, activity: _ClaudeActivity, *, after_result: bool = False
    ) -> None:
        with self._lock:
            if turn.stopped or turn.closing:
                return
            if activity.between_replies and not turn.pending and not turn.sending:
                if activity.background:
                    # Feed exactly one separate prompt per response boundary. A monitor
                    # can stay alive for hours and never reach process EOF.
                    queued = self.store.pop_next_queued_user_message(lid, delivery="pending")
                    if queued:
                        activity.queued_id = queued["id"]
                        turn.pending[queued["id"]] = queued
                        self.store.update_chat_lead(lid, status="running")
                elif after_result:
                    turn.closing = True
                    pipe.close()
                    return
            if turn.pending:
                activity.between_replies = False
                activity.close_at = None
        self._send_pending(turn, pipe, None)

    def _continue_reply(self, lid: str, turn: _Turn, output: dict[str, Any]) -> None:
        """Keep pre-steer text above the follow-up and subsequent output below it.

        Stop keeps targeting the same turn across follow-ups. Dequeued tasks get a new turn ID.
        """
        tools = output["tool_calls"]
        self.store.update_chat_message(
            turn.continuation_id or turn.reply_id,
            content="".join(output["acc_text"]).strip(),
            thoughts="".join(output["acc_thoughts"]),
            tool_calls=[t for t in tools if t["status"] != "running"],
            usage=dict(output["usage"]),
            status="done",
        )
        output["acc_text"].clear()
        output["acc_thoughts"].clear()
        output["usage"].clear()
        output["tool_calls"] = [t for t in tools if t["status"] == "running"]
        turn.continuation_id = self.store.add_chat_message(
            lead_id=lid, role="assistant", status="streaming", tool_calls=output["tool_calls"]
        )["id"]

    def _stream(
        self, lead: dict[str, Any], user: dict[str, Any], turn: _Turn, output: dict[str, Any]
    ) -> None:
        lid = lead["lead_id"]
        harness = lead["harness"]
        if not (exe := discover_cli_binaries().get(harness)):
            raise RuntimeError(f"CLI executable for harness {harness!r} was not found on PATH.")
        prompt = self._format_prompt_with_context(user)
        acp = harness == "agy" and harness in self.steerable
        if acp:
            cmd = [exe, "acp", "--process-per-session", "--dangerously-skip-permissions"]
            for directory in _default_extra_dirs():
                cmd.extend(["--add-dir", directory])
            payload = ""
        else:
            cmd, payload = self._build_command(
                harness=harness,
                exe=exe,
                model=lead["model"],
                effort=lead["effort"],
                native_session_id=lead["native_session_id"],
                prompt=prompt,
            )
        proc = subprocess.Popen(
            cmd,
            cwd=str(self.workdir),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=CREATE_NO_WINDOW,
        )
        assert proc.stdin and proc.stdout and proc.stderr
        errors: deque[str] = deque(maxlen=16)

        def read_lines(stream: TextIO) -> None:
            try:
                for line in stream:
                    turn.events.put(line)
            finally:
                turn.events.put(None)

        reader = threading.Thread(target=read_lines, args=(proc.stdout,), daemon=True)
        stderr = threading.Thread(target=errors.extend, args=(proc.stderr,), daemon=True)
        reader.start()
        stderr.start()
        codex = CodexTurn(proc.stdin, lead, self.workdir, prompt) if harness == "codex" else None
        last_flush = 0.0
        delta = _StreamDelta()
        dirty = False

        def continue_reply() -> None:
            nonlocal delta
            self._continue_reply(lid, turn, output)
            # Running tools were already saved with the new message.
            delta = _StreamDelta(sent_tools_json=json.dumps(output["tool_calls"], ensure_ascii=False))

        sid = lead["native_session_id"]
        agy = (
            AgyTurn(
                proc.stdin,
                self.workdir,
                sid,
                resolve_agy_model_slug(lead["model"], lead["effort"])[0],
                prompt,
            )
            if acp
            else None
        )
        provider = codex or agy
        claude = _ClaudeActivity() if harness == "claude" else None
        if claude and "--replay-user-messages" in cmd:
            claude.awaiting_initial = json.loads(payload)["uuid"]
        claude_result = False
        try:
            if provider:
                provider.start()
            else:
                proc.stdin.write(payload)
                proc.stdin.flush()
                if harness == "agy":
                    proc.stdin.close()
            while not turn.stopped:
                now = time.monotonic()
                if dirty and now - last_flush >= _FLUSH_INTERVAL:
                    dirty = False
                    last_flush = now
                    if fields := delta.changes(output):
                        self.store.update_chat_message(
                            turn.continuation_id or turn.reply_id, status="streaming", **fields
                        )
                # Flush a trailing delta even if the next tool is silent for minutes.
                timeout = max(0, last_flush + _FLUSH_INTERVAL - now) if dirty else None
                if claude and claude.close_at is not None:
                    remaining = max(0, claude.close_at - now)
                    timeout = remaining if timeout is None else min(remaining, timeout)
                if provider and turn.closing:
                    timeout = 15
                try:
                    line = turn.events.get(timeout=timeout)
                except Empty as exc:
                    if claude and claude.close_at is not None and time.monotonic() >= claude.close_at:
                        claude.close_at = None
                        self._claude_input(lid, turn, proc.stdin, claude, after_result=True)
                    if provider and turn.closing:
                        raise RuntimeError(f"{harness} did not exit after completing the turn") from exc
                    continue
                if line is None:
                    break
                if not line:
                    if claude:
                        self._claude_input(lid, turn, proc.stdin, claude)
                    else:
                        self._send_pending(turn, proc.stdin, provider)
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    event = {}
                if not isinstance(event, dict):
                    continue
                parsed = event or line.strip()
                if agy:
                    key = event.get("id")
                    follow = key in turn.sending and "method" not in event
                    if follow and event.get("error"):
                        # A failed follow-up must not abort the original prompt.
                        agy.discard_prompt(key)
                        mid = turn.sending.pop(key)
                        if event["error"].get("code") in (-32601, -32602):
                            self.store.update_chat_message(mid, status="queued", delivery="")
                        else:
                            self.store.update_chat_message(mid, delivery="unconfirmed")
                    else:
                        was_prompt = key in agy.prompts and "method" not in event
                        agy.consume(event, output)
                        if agy.session and agy.session != sid:
                            sid = agy.session
                            self.store.update_chat_lead(lid, native_session_id=sid)
                        if follow:
                            self.store.update_chat_message(turn.sending.pop(key), delivery="delivered")
                        if was_prompt and not agy.finished:
                            # ACP resolves the preceding prompt when steering. Tools can span both.
                            next_key = agy.active_prompt
                            if next_key in turn.sending:
                                self.store.update_chat_message(
                                    turn.sending.pop(next_key), delivery="delivered"
                                )
                            continue_reply()
                        if key == 4 and agy.ready:
                            self._send_pending(turn, proc.stdin, agy)
                    if agy.finished:
                        turn.closing = True
                        proc.stdin.close()
                    dirty = True
                    continue
                if codex:
                    key = event.get("id")
                    if key in turn.sending and "method" not in event:
                        # A rejected steer never reached this turn. Only retry explicit rejections.
                        accepted = (event.get("result") or {}).get("turnId") == codex.turn_id
                        state = "queued" if event.get("error") else "delivered" if accepted else "unconfirmed"
                        self.store.update_chat_message(
                            turn.sending.pop(key),
                            status="queued" if state == "queued" else "done",
                            delivery="" if state == "queued" else state,
                        )
                        if state == "delivered":
                            continue_reply()
                        continue
                    normalized = codex.consume(event, output["acc_text"])
                    if event.get("id") == 3:
                        self._send_pending(turn, proc.stdin, provider)
                    if codex.finished:
                        turn.closing = True
                        proc.stdin.close()
                        continue
                    if not normalized and event.get("method") != "item/agentMessage/delta":
                        continue
                    parsed = normalized or {}
                elif claude:
                    if event.get("type") == "result" and event.get("is_error"):
                        raise RuntimeError(event.get("result") or "Claude turn failed")
                    if claude.awaiting_initial:
                        # --resume can finish orphaned tasks before starting our prompt.
                        # Their results must not close stdin or advance the user queue.
                        if (
                            event.get("type") == "user"
                            and event.get("isReplay")
                            and event.get("uuid") == claude.awaiting_initial
                        ):
                            claude.awaiting_initial = None
                        elif event.get("type") == "result":
                            continue
                    claude.observe(event)
                    if event.get("isReplay") and event.get("uuid") in turn.sending:
                        mid = turn.sending.pop(event["uuid"])
                        self.store.update_chat_message(mid, delivery="delivered")
                        continue_reply()
                        if mid == claude.queued_id:
                            with self._lock:
                                claude.queued_id = None
                                assert turn.continuation_id is not None
                                turn.reply_id = turn.continuation_id
                                self.store.update_chat_lead(lid, active_turn_id=turn.reply_id)
                    if event.get("type") == "result":
                        claude_result = True
                        self._claude_input(lid, turn, proc.stdin, claude, after_result=True)
                new_sid = self._consume_stream_line(harness, parsed, claude=claude, **output)
                if new_sid and new_sid != sid:
                    sid = new_sid
                    self.store.update_chat_lead(lid, native_session_id=sid)
                dirty = True
            turn.closing = True
            if turn.stopped:
                return
            rc = proc.wait(timeout=15)
            stderr.join(timeout=1)
            if rc or (provider and not provider.finished) or (harness == "claude" and not claude_result):
                raise RuntimeError("".join(errors).strip()[-800:] or f"{harness} exited early (rc={rc})")
        finally:
            turn.closing = True
            if proc.poll() is None:
                kill_process_tree(proc)
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=15)
            reader.join(timeout=1)
            stderr.join(timeout=1)
            proc.stdin.close()
            proc.stdout.close()
            proc.stderr.close()

    @staticmethod
    def _build_command(
        *,
        harness: str,
        exe: str,
        model: str,
        effort: str,
        native_session_id: str,
        prompt: str,
        extra_dirs: list[str] | None = None,
    ) -> tuple[list[str], str]:
        dirs = _default_extra_dirs() if extra_dirs is None else list(extra_dirs)

        if harness == "claude":
            cmd = [
                exe,
                "-p",
                "--verbose",
                "--input-format",
                "stream-json",
                "--output-format",
                "stream-json",
                "--include-partial-messages",
                "--replay-user-messages",
                "--forward-subagent-text",
                "--dangerously-skip-permissions",
            ]
            for d in dirs:
                cmd += ["--add-dir", d]
            if model:
                cmd += ["--model", model]
            if effort:
                cmd += ["--effort", effort]
            if native_session_id:
                cmd += ["--resume", native_session_id]
            ndjson = (
                json.dumps(
                    {
                        "type": "user",
                        "uuid": str(uuid.uuid4()),
                        "message": {"role": "user", "content": prompt},
                    }
                )
                + "\n"
            )
            return cmd, ndjson

        if harness == "agy":
            # Note: Do NOT pass `--print` with `--input-format stream-json`: `--print` requires
            # a prompt flag value and consumes `"--input-format"` as the prompt (exiting rc=2).
            cmd = [
                exe,
                # Keep the orchestrator in this process tree so Force send also stops its work.
                "--no-server",
                "--input-format",
                "stream-json",
                "--output-format",
                "stream-json",
                "--mode",
                "auto",
                "--dangerously-skip-permissions",
            ]
            for d in dirs:
                cmd += ["--add-dir", d]
            slug, rem_effort = resolve_agy_model_slug(model, effort)
            if slug:
                cmd += ["--model", slug]
            if rem_effort:
                cmd += ["--effort", rem_effort]
            if native_session_id:
                cmd += ["--conversation", native_session_id]
            ndjson = json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
            return cmd, ndjson

        if harness == "codex":
            return [exe, "app-server", "--listen", "stdio://"], ""

        raise ValueError(f"Unsupported harness: {harness!r}")

    @staticmethod
    def _consume_stream_line(
        harness: str,
        line: str | dict[str, Any],
        *,
        acc_text: list[str],
        acc_thoughts: list[str],
        tool_calls: list[dict[str, Any]],
        usage: dict[str, Any],
        claude: _ClaudeActivity | None = None,
    ) -> str | None:
        try:
            ev = line if isinstance(line, dict) else json.loads(line)
        except ValueError:
            acc_text.append(line + "\n")
            return None
        if not isinstance(ev, dict):
            return None

        sid = str(
            ev.get("session_id")
            or ev.get("conversation_id")
            or ev.get("conversationId")
            or ev.get("thread_id")
            or ""
        )

        if harness == "codex":
            etype = ev.get("type")
            if etype == "thread.started":
                sid = str(ev.get("thread_id") or sid)
            elif etype in ("item.started", "item.completed"):
                item = ev.get("item") or {}
                itype = item.get("type")
                if itype == "reasoning" and etype == "item.completed":
                    if txt := item.get("text"):
                        acc_thoughts.append(str(txt) + "\n")
                elif itype == "agent_message" and etype == "item.completed":
                    if txt := item.get("text"):
                        if acc_text:
                            acc_text.append("\n")
                        acc_text.append(str(txt))
                elif itype in ("command_execution", "mcp_tool_call"):
                    name = item.get("tool") or item.get("command") or itype
                    status = item.get("status") or ("done" if etype == "item.completed" else "running")
                    cid = str(item.get("id") or len(tool_calls))
                    existing = next((t for t in tool_calls if t.get("id") == cid), None)
                    entry = {
                        "id": cid,
                        "name": str(name)[:140],
                        "status": str(status),
                        "output": str(item.get("aggregated_output") or "")[-400:],
                    }
                    if existing is not None:
                        existing.update(entry)
                    else:
                        tool_calls.append(entry)
            elif etype == "turn.completed" and isinstance(ev.get("usage"), dict):
                usage.update(ev["usage"])
            return sid or None

        if harness == "agy":
            ag_event = str(ev.get("event") or "")
            if ag_event == "init":
                return sid or None
            if ag_event == "step_update":
                su = ev.get("step_update") or {}
                sid = str(su.get("conversation_id") or sid)
                stype = str(su.get("step_type") or "")
                state = str(su.get("state") or "")
                if stype == "agent_response" and su.get("text_delta"):
                    acc_text.append(str(su["text_delta"]))
                elif stype in ("thought", "thinking", "agent_thought") and su.get("text_delta"):
                    acc_thoughts.append(str(su["text_delta"]))
                elif stype == "tool":
                    tinfo = su.get("tool_info") or {}
                    cid = f"step-{su.get('step_index', len(tool_calls))}"
                    tname = str(su.get("tool_name") or tinfo.get("name") or "tool")
                    tstatus = "error" if tinfo.get("error") else ("done" if state == "DONE" else "running")
                    targs = (
                        json.dumps(tinfo.get("parameters") or {}, ensure_ascii=False)[:240]
                        if tinfo.get("parameters")
                        else ""
                    )
                    existing = next((t for t in tool_calls if t.get("id") == cid), None)
                    if existing is not None:
                        existing["status"] = tstatus
                        if targs:
                            existing["args"] = targs
                    else:
                        tool_calls.append({"id": cid, "name": tname, "status": tstatus, "args": targs})
                elif su.get("subagent_info"):
                    subs = (su.get("subagent_info") or {}).get("subagents") or []
                    cid = f"sub-{su.get('step_index', len(tool_calls))}"
                    roles = ", ".join(str(s.get("role") or s.get("type_name") or "subagent") for s in subs)
                    tstatus = "done" if state == "DONE" else "running"
                    existing = next((t for t in tool_calls if t.get("id") == cid), None)
                    if existing is not None:
                        existing["status"] = tstatus
                    else:
                        tool_calls.append(
                            {"id": cid, "name": "invoke_subagent", "status": tstatus, "args": roles[:240]}
                        )
                if isinstance(su.get("usage"), dict):
                    usage.update(su["usage"])
                return sid or None
            if ag_event == "result":
                res = ev.get("result") or {}
                sid = str(res.get("conversation_id") or sid)
                if isinstance(res.get("usage"), dict):
                    usage.update(res["usage"])
                if str(res.get("status") or "") == "ERROR" and res.get("error"):
                    acc_text.append(f"\n⚠️ `agy` error: {res['error']}")
                elif not acc_text and isinstance(res.get("response"), str) and res["response"]:
                    acc_text.append(res["response"])
                return sid or None

        # Claude Code `stream-json` NDJSON events
        etype = str(ev.get("type") or "")
        if etype == "stream_event":
            inner = ev.get("event") or {}
            delta = inner.get("delta") or {}
            dtype = delta.get("type")
            if dtype == "text_delta":
                text = str(delta.get("text") or "")
                if claude:
                    claude.append_text(acc_text, text, delta=True)
                elif text:
                    acc_text.append(text)
            elif dtype == "thinking_delta":
                acc_thoughts.append(str(delta.get("thinking") or ""))
        elif etype == "assistant":
            msg = ev.get("message") or {}
            for blk in msg.get("content") or ():
                if not isinstance(blk, dict):
                    continue
                btype = blk.get("type")
                if btype == "tool_use":
                    cid = str(blk.get("id") or len(tool_calls))
                    if not any(t.get("id") == cid for t in tool_calls):
                        tool_calls.append(
                            {
                                "id": cid,
                                "name": str(blk.get("name") or "tool"),
                                "status": "running",
                                "args": json.dumps(blk.get("input") or {}, ensure_ascii=False)[:240],
                            }
                        )
                elif btype == "thinking" and not acc_thoughts and blk.get("thinking"):
                    acc_thoughts.append(str(blk["thinking"]))
                elif btype == "text" and blk.get("text"):
                    if claude:
                        claude.append_text(acc_text, str(blk["text"]), delta=False)
                    elif not acc_text:
                        acc_text.append(str(blk["text"]))
        elif etype == "user":
            msg = ev.get("message") or {}
            for blk in msg.get("content") or ():
                if isinstance(blk, dict) and blk.get("type") == "tool_result":
                    cid = str(blk.get("tool_use_id") or "")
                    for t in tool_calls:
                        if t.get("id") == cid:
                            t["status"] = "error" if blk.get("is_error") else "done"
        elif etype == "result":
            if not acc_text and isinstance(ev.get("result"), str) and ev["result"]:
                acc_text.append(ev["result"])
            if isinstance(ev.get("usage"), dict):
                usage.update(ev["usage"])
        return sid or None


_PEEK_CACHE: dict[str, Any] = {"ts": 0.0, "items": []}


def _newest_subdirs(root: Path, cap: int = 8) -> list[Path]:
    if not root.is_dir():
        return []
    dirs: list[tuple[float, Path]] = []
    try:
        with os.scandir(root) as it:
            for entry in it:
                if entry.is_dir(follow_symlinks=False):
                    try:
                        st_m = entry.stat(follow_symlinks=False).st_mtime
                        dirs.append((st_m, Path(entry.path)))
                    except OSError:
                        pass
    except OSError:
        return []
    dirs.sort(key=lambda pair: pair[0], reverse=True)
    return [d for _, d in dirs[:cap]]


def list_recent_worker_peeks(limit: int = 12) -> list[dict[str, Any]]:
    """Discover recent background worker transcripts across AGY, Claude, and Codex for read-only peek."""
    now = time.time()
    if _PEEK_CACHE["items"] and (now - float(_PEEK_CACHE["ts"])) < 20.0:
        return list(_PEEK_CACHE["items"])[:limit]

    items: list[dict[str, Any]] = []
    agy_brain = Path.home() / ".gemini" / "antigravity-cli" / "brain"
    for d in _newest_subdirs(agy_brain, cap=8):
        tr = d / ".system_generated" / "logs" / "transcript.jsonl"
        if tr.is_file():
            items.append(
                {
                    "worker_id": f"agy:{d.name}",
                    "harness": "agy",
                    "label": f"AGY Session {d.name[:8]}",
                    "path": str(tr),
                    "updated_at": tr.stat().st_mtime,
                }
            )
            if len(items) >= 4:
                break

    codex_sess = Path.home() / ".codex" / "sessions"
    c_found = 0
    for y in _newest_subdirs(codex_sess, cap=2):
        for m in _newest_subdirs(y, cap=2):
            for day in _newest_subdirs(m, cap=3):
                try:
                    files = sorted(day.glob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)
                except OSError:
                    files = []
                for tr in files[:4]:
                    items.append(
                        {
                            "worker_id": f"codex:{tr.stem}",
                            "harness": "codex",
                            "label": f"Codex {tr.stem[-12:]}",
                            "path": str(tr),
                            "updated_at": tr.stat().st_mtime,
                        }
                    )
                    c_found += 1
                    if c_found >= 4:
                        break
                if c_found >= 4:
                    break
            if c_found >= 4:
                break
        if c_found >= 4:
            break

    claude_proj = Path.home() / ".claude" / "projects"
    cl_found = 0
    for proj in _newest_subdirs(claude_proj, cap=4):
        try:
            files = sorted(proj.glob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)
        except OSError:
            files = []
        for tr in files[:2]:
            items.append(
                {
                    "worker_id": f"claude:{tr.stem}",
                    "harness": "claude",
                    "label": f"Claude {tr.stem[:10]}",
                    "path": str(tr),
                    "updated_at": tr.stat().st_mtime,
                }
            )
            cl_found += 1
            if cl_found >= 4:
                break
        if cl_found >= 4:
            break

    items.sort(key=lambda x: float(x.get("updated_at") or 0.0), reverse=True)
    _PEEK_CACHE["ts"] = now
    _PEEK_CACHE["items"] = items
    return items[:limit]


def read_worker_tail(worker_id: str, max_lines: int = 30) -> dict[str, Any]:
    """Read-only tail of a discovered background worker JSONL transcript (redacting raw env/secrets)."""
    peeks = {w["worker_id"]: w for w in list_recent_worker_peeks(limit=24)}
    target = peeks.get(worker_id)
    if target is None:
        raise KeyError(f"Worker transcript {worker_id!r} not found")
    path = Path(target["path"])
    with path.open("rb") as stream:
        offset = max(0, stream.seek(0, os.SEEK_END) - 65536)
        stream.seek(offset)
        tail = stream.read(65536)
    if offset:
        tail = tail.partition(b"\n")[2]
    raw_lines = tail.decode("utf-8", errors="replace").splitlines()[-max_lines:]
    entries: list[dict[str, str]] = []
    for ln in raw_lines:
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln)
            kind = str(obj.get("type") or obj.get("role") or "event")
            summary = (
                str(
                    obj.get("content")
                    or obj.get("summary")
                    or obj.get("message")
                    or json.dumps(obj, ensure_ascii=False)
                )
            )[:360]
            entries.append({"kind": kind, "summary": summary})
        except ValueError:
            entries.append({"kind": "raw", "summary": ln[:360]})
    return {**target, "entries": entries}
