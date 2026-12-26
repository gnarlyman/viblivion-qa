"""One isolated, tool-free Codex CLI turn per decision, with a replayable JSON event record."""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import time
from itertools import combinations
from pathlib import Path

from vibqa.play.drivers import Decision, DecisionRequest, user_prompt
from vibqa.play.v3 import action_keys
from vibqa.runners.common import kill_process_tree

_REDACTED_NOTICE = {"type": "error", "message": "[redacted]"}


def strict_schema(schema: dict) -> dict:
    """Expand optional action keys into closed alternatives for strict structured output."""
    props = schema["properties"]["action"]["properties"]
    variants = []
    for kind in props["type"]["enum"]:
        spec = action_keys(kind, clean="marker" not in props)
        required = [k for k, needed in spec.items() if needed]
        # An older protocol's schema may lack a newer optional field (press count).
        optional = [k for k, needed in spec.items() if not needed and k in props]
        for n in range(len(optional) + 1):
            for extra in combinations(optional, n):
                keys = required + list(extra)
                if kind == "go_to" and len(keys) != 2:
                    continue
                fields = {k: props[k] for k in keys}
                fields["type"] = {"type": "string", "enum": [kind]}
                variants.append(
                    {"type": "object", "properties": fields, "additionalProperties": False, "required": keys}
                )
    return {
        **schema,
        "properties": {**schema["properties"], "action": {"anyOf": variants}},
        "required": list(schema["properties"]),
    }


def closed_schema(schema: dict, *, root: bool = True) -> dict:
    """The same for a reply with several actions, such as a plan. Strict output wants every key named. At the
    top, one that may be left out may be null (`without_nulls` drops it again). Further down each choice of
    keys is a shape of its own: with nulls to write after a name, Astra could not close the action where it
    meant to and wrote on inside the name, as in "survey containerarchetype=" (AI-647)."""
    if "anyOf" in schema:
        return {"anyOf": [closed_schema(x, root=False) for x in schema["anyOf"]]}
    if "items" in schema:
        return {**schema, "items": closed_schema(schema["items"], root=False)}
    if "properties" not in schema:
        return schema
    props = {k: closed_schema(v, root=False) for k, v in schema["properties"].items()}
    needed = [k for k in props if k in (schema.get("required") or ())]
    spare = [k for k in props if k not in needed]

    def shape(fields: dict) -> dict:
        return {"type": "object", "properties": fields, "required": list(fields),
                "additionalProperties": False}

    if root:
        return shape({k: {"anyOf": [v, {"type": "null"}]} if k in spare else v for k, v in props.items()})
    shapes = [shape({k: props[k] for k in props if k in needed or k in extra})
              for n in range(len(spare) + 1) for extra in combinations(spare, n)]
    return shapes[0] if len(shapes) == 1 else {"anyOf": shapes}


def without_nulls(value: object) -> object:
    if isinstance(value, dict):
        return {k: without_nulls(v) for k, v in value.items() if v is not None}
    return [without_nulls(v) for v in value] if isinstance(value, list) else value


# What the CLI adds to every call: tools, how to work in a team, skills, the folder. She uses none of it.
LEAN = {"shell_type": "disabled", "apply_patch_tool_type": None, "experimental_supported_tools": [],
        "supports_search_tool": False, "tool_mode": "direct", "multi_agent_version": "disabled",
        "base_instructions": "", "model_messages": None}
SPARE = ("include_permissions_instructions", "include_environment_context", "skills.include_instructions",
         "include_apps_instructions")


def lean_catalog(exe: str, model: str) -> dict | None:
    """The CLI's own entry for this model, without its tools. None when it does not tell."""
    try:
        told = subprocess.run([exe, "debug", "models"], stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        listed = json.loads(told.stdout.decode("utf-8"))["models"]
        entry = next(m for m in listed if m["slug"] == model)
        return {"models": [{**entry, **{k: v for k, v in LEAN.items() if k in entry}}]}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError,
            StopIteration):
        return None


def parse_codex_response(raw: str) -> tuple[str, str, str, dict]:
    """Require one fresh thread, one model message, no tools, and a completed turn."""
    try:
        record = json.loads(raw)
        model = record["model"]
        start, turn, *notices, message, done = record["events"]
        if len(notices) > 5 or any(event != _REDACTED_NOTICE for event in notices):
            raise ValueError("unexpected Codex events")
        sid = start["thread_id"]
        item = message["item"]
        if (
            start["type"] != "thread.started"
            or turn["type"] != "turn.started"
            or message["type"] != "item.completed"
            or item["type"] != "agent_message"
            or item.get("phase") not in ("final_answer", None)
            or done["type"] != "turn.completed"
            or not all(isinstance(s, str) and s.strip() for s in (sid, model, item["text"]))
        ):
            raise ValueError("invalid Codex turn")
        u = done["usage"]
        counts = {
            "input_tokens": u["input_tokens"],
            "output_tokens": u["output_tokens"],
            "cache_read_input_tokens": u.get("cached_input_tokens", 0),
            "cache_creation_input_tokens": u.get("cache_write_input_tokens", 0),
            "reasoning_output_tokens": u.get("reasoning_output_tokens", 0),
        }
        if not all(type(n) is int and n >= 0 for n in counts.values()):
            raise ValueError("invalid Codex token counts")
        counts["input_tokens"] -= counts["cache_read_input_tokens"]
        if counts["input_tokens"] < 0 or not counts["output_tokens"]:
            raise ValueError("inconsistent Codex token counts")
        return item["text"], sid, model, counts
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("malformed Codex response") from exc


class CodexCliDriver:
    name = "codex-cli"

    def __init__(
        self,
        model: str,
        rules_text: str,
        *,
        workdir: Path,
        schema: dict,
        timeout_s: float = 120.0,
        effort: str | None = None,
        exe: str | None = None,
    ):
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("Codex timeout must be finite and positive")
        self.model = model
        self.workdir = workdir.resolve()
        self.exe = exe or shutil.which("codex")
        if not self.exe:
            raise ValueError("codex CLI not found on PATH")
        self.timeout_s = timeout_s
        self.effort = effort
        self.rules_file = self.workdir / "rules.txt"
        self.schema_file = self.workdir / "reply.schema.json"
        self.rules = rules_text
        self.one_action = "action" in schema["properties"]
        self.schema = strict_schema(schema) if self.one_action else closed_schema(schema)
        self._prepared = False
        self.catalog_file = self.workdir / "models.json"
        self._lean = self._lean_works = False

    def _prepare(self) -> None:
        # The session checks for reused IDs before decide(). Never overwrite another run's files.
        if self._prepared:
            return
        self.workdir.mkdir(parents=True, exist_ok=True)
        with self.rules_file.open("x", encoding="utf-8") as fh:
            fh.write(self.rules)
        with self.schema_file.open("x", encoding="utf-8") as fh:
            json.dump(self.schema, fh)
        if catalog := lean_catalog(self.exe, self.model):
            self.catalog_file.write_text(json.dumps(catalog), encoding="utf-8")
            self._lean = True
        self._prepared = True

    def command(self, image: Path | None) -> list[str]:
        args = [
            self.exe,
            "exec",
            "--json",
            "--ephemeral",
            "--ignore-user-config",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "-c",
            'approval_policy="never"',
            "-c",
            'web_search="disabled"',
            "-c",
            "project_doc_max_bytes=0",
            "-c",
            "model_instructions_file=" + json.dumps(str(self.rules_file)),
            "--model",
            self.model,
            "--output-schema",
            str(self.schema_file),
        ]
        for flag in ("shell_tool", "unified_exec", "apps", "multi_agent"):
            args.extend(["--disable", flag])
        if self._lean:
            args.extend(["-c", "model_catalog_json=" + json.dumps(str(self.catalog_file))])
            for key in SPARE:
                args.extend(["-c", key + "=false"])
        if self.effort:
            args.extend(["-c", "model_reasoning_effort=" + json.dumps(self.effort)])
        if image:
            args.extend(["--image", str(image.resolve())])
        return [*args, "-"]

    def decide(self, request: DecisionRequest) -> Decision:
        """The CLI adds 5,400 tokens of its own to every call, and 1,500 with a short entry for the model
        (AI-722). A version that does not take the entry gets its usual call instead."""
        out = self._turn(request)
        if self._lean and not self._lean_works:
            self._lean_works = out.error is None
            if (out.error or "").startswith(("empty output", "codex_error")) and not request.cancel():
                self._lean = False
                out = self._turn(request)
        return out

    def _turn(self, request: DecisionRequest) -> Decision:
        prompt = user_prompt(request)
        start = time.monotonic()

        def failed(reason: str) -> Decision:
            return Decision(
                None, prompt=prompt, cost_usd=None, latency_s=time.monotonic() - start, error=reason
            )

        if request.cancel():
            return failed("cancelled")
        if request.screenshot:
            try:
                with request.screenshot.open("rb") as image:
                    if image.read(8) != b"\x89PNG\r\n\x1a\n":
                        return failed("screenshot_not_png")
            except OSError:
                return failed("screenshot_unreadable")
        try:
            self._prepare()
            with subprocess.Popen(
                self.command(request.screenshot),
                cwd=self.workdir,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                encoding="utf-8",
                errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ) as proc:
                data = prompt
                try:
                    while True:
                        remaining = request.time_left(self.timeout_s - (time.monotonic() - start))
                        if remaining <= 0 or request.cancel():
                            return failed("driver_timeout" if remaining <= 0 else "cancelled")
                        try:
                            output, _ = proc.communicate(data, timeout=min(remaining, 0.5))
                            break
                        except subprocess.TimeoutExpired:
                            data = None
                finally:
                    if proc.poll() is None:
                        kill_process_tree(proc)
        except OSError as exc:
            return failed(f"launch_failed: {exc}")
        if not output.strip():
            return failed(f"empty output rc={proc.returncode}")
        events = []
        try:
            events = [json.loads(line) for line in output.splitlines() if line.strip()]
            # A completed CLI turn may contain intermediate error notices before its one
            # answer. Keep their positions for replay without retaining provider messages.
            for i, event in enumerate(events):
                if (
                    isinstance(event, dict) and event.keys() == {"type", "message"}
                    and event["type"] == "error" and isinstance(event["message"], str)
                    and event["message"].strip()
                ):
                    events[i] = _REDACTED_NOTICE
            # Exec JSONL identifies the thread, not a resolved backend model. Keep the exact CLI argument.
            raw = json.dumps({"model": self.model, "events": events}, separators=(",", ":"))
            text, _, model_id, usage = parse_codex_response(raw)
            if proc.returncode or len(raw) > 20000:
                raise ValueError("incomplete response")
            reply = text if self.one_action else without_nulls(json.loads(text))
        except (ValueError, RecursionError):
            # Do not save arbitrary tool payloads, echoed prompts or provider error messages.
            kinds = []
            for event in events[:12]:
                if isinstance(event, dict):
                    item = event.get("item")
                    kind = item.get("type") if isinstance(item, dict) else event.get("type")
                    if isinstance(kind, str) and kind.replace(".", "").replace("_", "").isalpha():
                        kinds.append(kind[:32])
            return failed(f"codex_error: unexpected events {kinds} rc={proc.returncode}")
        return Decision(
            reply,
            raw=raw,
            prompt=prompt,
            model_id=model_id,
            cost_usd=None,
            usage=usage,
            latency_s=time.monotonic() - start,
        )
