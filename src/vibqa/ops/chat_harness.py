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
from pathlib import Path
from typing import Any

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


def discover_cli_binaries() -> dict[str, str | None]:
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


class LeadChatCoordinator:
    """Manages persistent streaming sessions and queues for @agy-lead, @claude-lead, and @codex-lead."""

    def __init__(self, store: OpsStore, *, workdir: Path, auto_drain_queued: bool = True) -> None:
        self.store = store
        self.workdir = Path(workdir).resolve()
        self._lock = threading.RLock()
        self._procs: dict[str, subprocess.Popen[str]] = {}
        self._interrupted: set[str] = set()
        self.reconcile_orphaned_turns(drain_queued=auto_drain_queued)

    def reconcile_orphaned_turns(self, *, drain_queued: bool = True) -> list[str]:
        """Clean up `running`/`streaming` DB rows orphaned by a prior WebUI server restart."""
        cleaned: list[str] = []
        for lead in self.store.list_chat_leads():
            lid = lead["lead_id"]
            proc_dead = lid not in self._procs or self._procs[lid].poll() is not None
            if lead["status"] == "running" and proc_dead:
                cleaned.append(lid)
                for msg in self.store.list_chat_messages(lid, limit=10):
                    if msg.get("status") == "streaming":
                        note = "\n\n_(Interrupted by WebUI service restart)_"
                        body = (str(msg.get("content") or "").rstrip() + note).strip()
                        self.store.update_chat_message(msg["id"], content=body, status="interrupted")
                self.store.update_chat_lead(lid, status="idle", active_turn_id=None)

            if drain_queued and int(lead.get("queued_count") or 0) > 0:
                with self._lock:
                    busy = lid in self._procs and self._procs[lid].poll() is None
                    if not busy:
                        next_user = self.store.pop_next_queued_user_message(lid)
                        if next_user is not None:
                            reply = self.store.add_chat_message(
                                lead_id=lid, role="assistant", content="", status="streaming"
                            )
                            self.store.update_chat_lead(
                                lid, status="running", active_turn_id=reply["id"], last_error=""
                            )
                            t = threading.Thread(
                                target=self._run_turn_loop,
                                args=(lid, next_user, int(reply["id"])),
                                daemon=True,
                                name=f"ops-chat-{lid}",
                            )
                            t.start()
        return cleaned

    def send_user_message(
        self,
        lead_id: str,
        text: str,
        *,
        context: dict[str, Any] | None = None,
        model: str | None = None,
        effort: str | None = None,
    ) -> dict[str, Any]:
        lead = self.store.get_chat_lead(lead_id)
        if lead is None:
            raise KeyError(f"Unknown lead_id: {lead_id!r}")
        clean = str(text or "").strip()
        if not clean:
            raise ValueError("Message text must not be empty")

        if model or effort:
            lead = self.store.update_chat_lead(
                lead_id,
                **({"model": model} if model else {}),
                **({"effort": effort} if effort else {}),
            )

        with self._lock:
            busy = lead_id in self._procs and self._procs[lead_id].poll() is None
            user_msg = self.store.add_chat_message(
                lead_id=lead_id,
                role="user",
                content=clean,
                context=context or {},
                status="queued" if busy else "done",
            )
            if busy:
                return {"queued": True, "user_message": user_msg, "lead": lead}

            assistant_msg = self.store.add_chat_message(
                lead_id=lead_id,
                role="assistant",
                content="",
                status="streaming",
            )
            self.store.update_chat_lead(
                lead_id, status="running", active_turn_id=assistant_msg["id"], last_error=""
            )
            t = threading.Thread(
                target=self._run_turn_loop,
                args=(lead_id, user_msg, assistant_msg["id"]),
                daemon=True,
                name=f"ops-chat-{lead_id}",
            )
            t.start()
            return {
                "queued": False,
                "user_message": user_msg,
                "assistant_message": assistant_msg,
                "lead": lead,
            }

    def interrupt(self, lead_id: str) -> dict[str, Any]:
        with self._lock:
            proc = self._procs.get(lead_id)
            if proc is None or proc.poll() is not None:
                self.store.update_chat_lead(lead_id, status="idle", active_turn_id=None)
                return {"interrupted": False, "lead_id": lead_id}
            self._interrupted.add(lead_id)
            kill_process_tree(proc.pid)
            return {"interrupted": True, "lead_id": lead_id}

    def reset_session(self, lead_id: str) -> dict[str, Any]:
        self.interrupt(lead_id)
        lead = self.store.update_chat_lead(
            lead_id, native_session_id="", status="idle", active_turn_id=None, last_error=""
        )
        self.store.add_chat_message(
            lead_id=lead_id,
            role="system",
            content="Started a fresh Lead conversation thread.",
            status="done",
        )
        return lead

    def _run_turn_loop(self, lead_id: str, first_user_msg: dict[str, Any], first_reply_id: int) -> None:
        current_user = first_user_msg
        reply_id = first_reply_id
        while True:
            self._execute_single_turn(lead_id, current_user, reply_id)
            with self._lock:
                next_user = self.store.pop_next_queued_user_message(lead_id)
                if next_user is None:
                    self._procs.pop(lead_id, None)
                    self.store.update_chat_lead(lead_id, status="idle", active_turn_id=None)
                    return
                next_reply = self.store.add_chat_message(
                    lead_id=lead_id,
                    role="assistant",
                    content="",
                    status="streaming",
                )
                reply_id = int(next_reply["id"])
                self.store.update_chat_lead(lead_id, status="running", active_turn_id=reply_id)
                current_user = next_user

    def _format_prompt_with_context(self, user_msg: dict[str, Any]) -> str:
        ctx = user_msg.get("context") or {}
        text = str(user_msg.get("content") or "")
        if not ctx:
            return text
        ctx_line = json.dumps(ctx, ensure_ascii=False, separators=(", ", ": "))
        return f"[WebUI Active Context: {ctx_line}]\n\n{text}"

    def _execute_single_turn(self, lead_id: str, user_msg: dict[str, Any], reply_id: int) -> None:
        lead = self.store.get_chat_lead(lead_id)
        if lead is None:
            return
        harness = lead["harness"]
        bins = discover_cli_binaries()
        exe = bins.get(harness)
        if not exe:
            err = f"CLI executable for harness {harness!r} was not found on PATH."
            self.store.update_chat_message(reply_id, content=f"⚠️ {err}", status="error")
            self.store.update_chat_lead(lead_id, last_error=err)
            return

        prompt = self._format_prompt_with_context(user_msg)
        cmd, stdin_payload = self._build_command(
            harness=harness,
            exe=exe,
            model=lead["model"],
            effort=lead["effort"],
            native_session_id=lead["native_session_id"],
            prompt=prompt,
        )

        acc_text: list[str] = []
        acc_thoughts: list[str] = []
        tool_calls: list[dict[str, Any]] = []
        usage: dict[str, Any] = {}
        discovered_sid = lead["native_session_id"]
        last_flush = 0.0

        def flush_delta(*, force: bool = False) -> None:
            nonlocal last_flush
            now = time.monotonic()
            if not force and (now - last_flush) < 0.08:
                return
            last_flush = now
            self.store.update_chat_message(
                reply_id,
                content="".join(acc_text),
                thoughts="".join(acc_thoughts),
                tool_calls=tool_calls,
                status="streaming",
                usage=usage,
            )

        try:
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
            with self._lock:
                self._procs[lead_id] = proc
                self._interrupted.discard(lead_id)

            assert proc.stdin is not None
            proc.stdin.write(stdin_payload)
            proc.stdin.close()

            assert proc.stdout is not None
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue
                sid = self._consume_stream_line(
                    harness,
                    line,
                    acc_text=acc_text,
                    acc_thoughts=acc_thoughts,
                    tool_calls=tool_calls,
                    usage=usage,
                )
                if sid and sid != discovered_sid:
                    discovered_sid = sid
                    self.store.update_chat_lead(lead_id, native_session_id=discovered_sid)
                flush_delta(force=False)

            stderr_text = (proc.stderr.read() if proc.stderr else "").strip()
            rc = proc.wait(timeout=15)

            was_interrupted = lead_id in self._interrupted
            if was_interrupted:
                self.store.update_chat_message(
                    reply_id,
                    content="".join(acc_text) or "_(Interrupted by operator)_",
                    thoughts="".join(acc_thoughts),
                    tool_calls=tool_calls,
                    status="interrupted",
                    usage=usage,
                )
                return

            if rc != 0 and not "".join(acc_text).strip():
                err_msg = stderr_text[:800] or f"{harness} exited with code {rc}"
                self.store.update_chat_message(
                    reply_id,
                    content=f"⚠️ `{harness}` error (rc={rc}):\n```\n{err_msg}\n```",
                    thoughts="".join(acc_thoughts),
                    tool_calls=tool_calls,
                    status="error",
                    usage=usage,
                )
                self.store.update_chat_lead(lead_id, last_error=err_msg[:240])
                return

            self.store.update_chat_message(
                reply_id,
                content="".join(acc_text).strip() or "_(Completed with no text output)_",
                thoughts="".join(acc_thoughts),
                tool_calls=tool_calls,
                status="done",
                usage=usage,
            )
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"
            self.store.update_chat_message(
                reply_id,
                content=("".join(acc_text) + f"\n\n⚠️ {err}").strip(),
                thoughts="".join(acc_thoughts),
                tool_calls=tool_calls,
                status="error",
                usage=usage,
            )
            self.store.update_chat_lead(lead_id, last_error=err[:240])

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
            ndjson = json.dumps({"type": "user", "message": {"role": "user", "content": prompt}}) + "\n"
            return cmd, ndjson

        if harness == "agy":
            # Note: Do NOT pass `--print` with `--input-format stream-json`: `--print` requires
            # a prompt flag value and consumes `"--input-format"` as the prompt (exiting rc=2).
            cmd = [
                exe,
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
            if native_session_id:
                cmd = [
                    exe,
                    "exec",
                    "resume",
                    "--dangerously-bypass-approvals-and-sandbox",
                    "--json",
                ]
                if model:
                    cmd += ["-m", model]
                if effort:
                    cmd += ["-c", f'model_reasoning_effort="{effort}"']
                cmd += [native_session_id, "-"]
            else:
                cmd = [
                    exe,
                    "exec",
                    "--dangerously-bypass-approvals-and-sandbox",
                    "--json",
                ]
                for d in dirs:
                    cmd += ["--add-dir", d]
                if model:
                    cmd += ["-m", model]
                if effort:
                    cmd += ["-c", f'model_reasoning_effort="{effort}"']
                cmd.append("-")
            return cmd, prompt + "\n"

        raise ValueError(f"Unsupported harness: {harness!r}")

    @staticmethod
    def _consume_stream_line(
        harness: str,
        line: str,
        *,
        acc_text: list[str],
        acc_thoughts: list[str],
        tool_calls: list[dict[str, Any]],
        usage: dict[str, Any],
    ) -> str | None:
        try:
            ev = json.loads(line)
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
                elif stype == "tool":
                    tinfo = su.get("tool_info") or {}
                    cid = f"step-{su.get('step_index', len(tool_calls))}"
                    tname = str(su.get("tool_name") or tinfo.get("name") or "tool")
                    tstatus = (
                        "error"
                        if tinfo.get("error")
                        else ("done" if state == "DONE" else "running")
                    )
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
                acc_text.append(str(delta.get("text") or ""))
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
                elif btype == "text" and not acc_text and blk.get("text"):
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
            if not acc_text and isinstance(ev.get("result"), str):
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
    raw_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-max_lines:]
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
