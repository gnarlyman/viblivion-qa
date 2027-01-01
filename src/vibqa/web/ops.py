"""FastAPI routes for the `#ops` Multi-Team Command Page and Global Slide-Over Chat Drawer."""

from __future__ import annotations

import json
from itertools import zip_longest
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.ops.chat_harness import (
    discover_cli_binaries,
    list_recent_worker_peeks,
    read_worker_tail,
)
from vibqa.ops.chat_service import ChatClient, ChatUnavailable, EventStore
from vibqa.ops.cli_handlers import resolve_main_qa_repo
from vibqa.ops.quotas import read_bridge_and_stack_status, read_quota_snapshot
from vibqa.ops.store import VALID_QUEUES, certified_build_file, ops_db_path
from vibqa.ops.tracker import TRACKER_PREFIXES, VALID_PREFIXES, IssueTrackerManager
from vibqa.web.ops_documents import DocumentRequest, preview_document


class ChatSendBody(BaseModel):
    text: str
    context: dict[str, Any] = Field(default_factory=dict)
    model: str | None = None
    effort: str | None = None
    delivery: Literal["auto", "queue", "force"] = "auto"
    expected_turn_id: int | None = None


class WorkOrderBody(BaseModel):
    queue: str = "queue:qa-and-play-engineering"
    kind: str = "OPERATOR_TASK"
    title: str
    summary: str = ""
    dedupe_key: str = ""
    routing_tag: str = ""
    issue_id: str = ""
    priority: int = 60
    write_scope: list[str] = Field(default_factory=list)
    payload: dict[str, Any] = Field(default_factory=dict)


class TrackerCreateBody(BaseModel):
    prefix: str
    title: str
    domain: str
    status: str = "**OPEN**"
    summary: str = ""
    refs: str = "-"
    readme_markdown: str = ""
    commit_and_push: bool = True


class IncidentActionBody(BaseModel):
    status: str
    promoted_issue_id: str = ""


def register_ops_routes(app: FastAPI, cfg: AppConfig, db: Database) -> None:
    store = EventStore(ops_db_path(cfg), db)
    chat = ChatClient(store, cfg.repo_root)

    def command(action: str, lead_id: str, **params: Any) -> dict[str, Any]:
        try:
            return chat.request(action, lead_id, **params)
        except ChatUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409 if action == "reset" else 422, detail=str(exc)) from exc

    tracker = IssueTrackerManager(
        resolve_main_qa_repo(cfg),
        lock_path=cfg.artifacts_root / "ops" / "tracker.lock",
    )
    app.state.ops_store = store
    app.state.ops_chat = chat

    def _certified_build() -> dict[str, Any] | None:
        cf = certified_build_file(cfg)
        if cf.is_file():
            try:
                return json.loads(cf.read_text(encoding="utf-8"))
            except Exception:
                pass
        builds = db.list_builds() if hasattr(db, "list_builds") else []
        vib_builds = [b for b in builds if b.get("engine_kind") == "viblivion" and b.get("status") == "ready"]
        if vib_builds:
            b = vib_builds[0]
            return {
                "build_id": b["id"],
                "label": b.get("label"),
                "git_sha": b.get("git_sha"),
                "branch": b.get("branch"),
            }
        return None

    @app.get("/api/ops/overview")
    def api_ops_overview(refresh_quotas: bool = Query(default=False)) -> dict[str, Any]:
        active_runs = db.active_runs()
        ai_sessions = app.state.ai_index.active() if hasattr(app.state, "ai_index") else []
        gpu_used = len(active_runs) + len(ai_sessions)
        return {
            "leads": store.list_chat_leads(),
            "chat_service": chat.status(),
            "cli_binaries": discover_cli_binaries(),
            "leases": store.list_leases(),
            "work_orders": store.list_work_orders(limit=40),
            "incidents": store.list_raw_incidents(status="unreviewed", limit=20),
            "workers": list_recent_worker_peeks(limit=10),
            "quotas": read_quota_snapshot(refresh=bool(refresh_quotas)),
            "certified_build": _certified_build(),
            "gpu_slots": {
                "active_runs": len(active_runs),
                "ai_sessions": len(ai_sessions),
                "used": gpu_used,
                "cap": 12,
            },
            **read_bridge_and_stack_status(),
        }

    @app.post("/api/ops/document")
    def api_ops_document(body: DocumentRequest) -> dict[str, str]:
        return preview_document(cfg, store, body)

    @app.get("/api/ops/chat/{lead_id}")
    def api_ops_chat_history(
        lead_id: str, limit: int = Query(default=80, ge=1, le=300), compact: bool = Query(default=False)
    ) -> dict[str, Any]:
        lead = store.get_chat_lead(lead_id)
        if lead is None:
            raise HTTPException(status_code=404, detail=f"Unknown lead: {lead_id}")
        messages = store.list_chat_messages(lead_id, limit=limit)
        if compact:
            for msg in messages:
                thoughts = msg.get("thoughts") or ""
                if msg["status"] != "streaming" and len(thoughts) > 1600:
                    msg.update(thoughts_len=len(thoughts), thoughts_truncated=True, thoughts=thoughts[:1600])
        return {"lead": lead, "messages": messages}

    @app.get("/api/ops/chat/{lead_id}/messages/{message_id}")
    def api_ops_chat_message(lead_id: str, message_id: int) -> dict[str, Any]:
        msg = store.get_chat_message(lead_id, message_id)
        if msg is None:
            raise HTTPException(status_code=404, detail="Message not found")
        return {"message": msg}

    @app.post("/api/ops/chat/{lead_id}/send")
    def api_ops_chat_send(lead_id: str, body: ChatSendBody) -> dict[str, Any]:
        raw = str(body.text or "").strip()
        if not raw:
            raise HTTPException(status_code=422, detail="Message text cannot be empty")

        # Fast-path `/ticket <queue_or_title>` drops a work order directly with 0 LLM tokens!
        if raw.startswith("/ticket "):
            rest = raw[len("/ticket ") :].strip()
            q = {
                "agy-lead": "queue:engineering",
                "codex-lead": "queue:scenarios-and-gates",
                "claude-lead": "queue:qa-and-play-engineering",
            }.get(lead_id, "queue:qa-and-play-engineering")
            wo = store.enqueue_work_order(
                queue=q,
                kind="OPERATOR_TASK",
                title=rest[:160] or "Operator task",
                summary=rest,
                payload={"context": body.context, "from_lead_tab": lead_id},
            )
            sys_msg = store.add_chat_message(
                lead_id=lead_id,
                role="system",
                content=f"Queued ticket #{wo['id']} onto `{q}`: **{wo['title']}**",
                context=body.context,
            )
            return {"ticket": wo, "system_message": sys_msg}

        return command(
            "send",
            lead_id,
            text=raw,
            context=body.context,
            model=body.model,
            effort=body.effort,
            delivery=body.delivery,
            expected_turn_id=body.expected_turn_id,
        )

    @app.post("/api/ops/chat/{lead_id}/queued/{message_id}/steer")
    def api_ops_steer_queued(lead_id: str, message_id: int, expected_turn_id: int) -> dict[str, Any]:
        return command("steer_queued", lead_id, message_id=message_id, expected_turn_id=expected_turn_id)

    @app.post("/api/ops/chat/{lead_id}/queued/{message_id}/force")
    def api_ops_force_queued(lead_id: str, message_id: int, expected_turn_id: int) -> dict[str, Any]:
        return command("force_queued", lead_id, message_id=message_id, expected_turn_id=expected_turn_id)

    @app.post("/api/ops/chat/{lead_id}/interrupt")
    def api_ops_chat_interrupt(lead_id: str, expected_turn_id: int | None = None) -> dict[str, Any]:
        return command("interrupt", lead_id, expected_turn_id=expected_turn_id)

    @app.post("/api/ops/chat/{lead_id}/reset")
    def api_ops_chat_reset(lead_id: str) -> dict[str, Any]:
        return {"lead": command("reset", lead_id)}

    @app.get("/api/ops/workers/{worker_id:path}")
    def api_ops_worker_peek(worker_id: str, lines: int = Query(default=30, ge=5, le=120)) -> dict[str, Any]:
        try:
            return read_worker_tail(worker_id, max_lines=lines)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/ops/work-orders")
    def api_ops_create_work_order(body: WorkOrderBody) -> dict[str, Any]:
        if body.queue not in VALID_QUEUES:
            raise HTTPException(status_code=422, detail=f"queue must be one of {VALID_QUEUES}")
        try:
            wo = store.enqueue_work_order(
                queue=body.queue,
                kind=body.kind,
                title=body.title,
                summary=body.summary,
                dedupe_key=body.dedupe_key,
                routing_tag=body.routing_tag,
                issue_id=body.issue_id,
                priority=body.priority,
                write_scope=body.write_scope,
                payload=body.payload,
            )
            return {"work_order": wo}
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/ops/leases/{slot_name}/release")
    def api_ops_release_lease(slot_name: str) -> dict[str, Any]:
        try:
            return {"lease": store.release_lease(slot_name, force=True)}
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/ops/incidents/{incident_id}")
    def api_ops_update_incident(incident_id: int, body: IncidentActionBody) -> dict[str, Any]:
        try:
            return {
                "incident": store.mark_incident(
                    incident_id, status=body.status, promoted_issue_id=body.promoted_issue_id
                )
            }
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/ops/tracker/search")
    def api_ops_tracker_search(
        q: str = Query(default=""),
        prefix: str = Query(default=""),
        open_only: bool = Query(default=False),
        limit: int = Query(default=35, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        resolved_only: bool = Query(default=False),
    ) -> dict[str, Any]:
        if open_only and resolved_only:
            raise HTTPException(status_code=422, detail="Choose either open or resolved issues.")
        matches = tracker.search(q, prefix=prefix, include_resolved=not open_only, limit=None)
        if resolved_only:
            matches = [row for row in matches if row["resolved"]]
        # The file groups entire sections by prefix. Interleave them before slicing
        # so a long section cannot fill the first page. Put an exact ID first.
        groups: dict[str, list[dict[str, Any]]] = {key: [] for key in TRACKER_PREFIXES}
        for row in matches:
            groups[row["prefix"]].append(row)
        for group in groups.values():
            group.sort(key=lambda row: (row["resolved"], -row["number"]))
        ordered = [row for batch in zip_longest(*groups.values()) for row in batch if row]
        if q.strip():
            query_id = q.strip().upper()
            ordered.sort(key=lambda row: row["id"] != query_id)
        rows = ordered[offset : offset + limit]
        return {"count": len(rows), "total": len(ordered), "rows": rows}

    @app.get("/api/ops/tracker/{issue_id}")
    def api_ops_tracker_get(issue_id: str) -> dict[str, Any]:
        item = tracker.get_issue(issue_id)
        if item is None:
            raise HTTPException(status_code=404, detail=f"Issue {issue_id} not found")
        return item

    @app.post("/api/ops/tracker")
    def api_ops_tracker_create(body: TrackerCreateBody) -> dict[str, Any]:
        if body.prefix.upper() not in VALID_PREFIXES:
            raise HTTPException(status_code=422, detail=f"prefix must be one of {VALID_PREFIXES}")
        try:
            return tracker.create_issue(
                prefix=body.prefix,
                title=body.title,
                domain=body.domain,
                status=body.status,
                summary=body.summary,
                refs=body.refs,
                readme_markdown=body.readme_markdown,
                commit_and_push=body.commit_and_push,
            )
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
