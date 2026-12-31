"""Tests for `vibqa.ops`, career build rollover/mods, and planner issue reporting."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from vibqa.config import AppConfig
from vibqa.ops.chat_harness import LeadChatCoordinator
from vibqa.ops.store import OpsStore, certified_build_file, scopes_overlap
from vibqa.ops.tracker import IssueTrackerManager
from vibqa.play import career, codex_driver
from vibqa.rt_play import minds, pilot
from vibqa.web.app import create_app


def test_write_scope_overlap_detection() -> None:
    assert scopes_overlap(["src/vibqa/web/**"], ["src/vibqa/play/**"])[0] is False
    assert scopes_overlap(["src/vibqa/play/**"], ["src/vibqa/play/duel.py"])[0] is True
    assert scopes_overlap(["scenarios/scripts/s_a.txt"], ["scenarios/scripts/s_b.txt"])[0] is False
    assert scopes_overlap(["src/vibqa/web/ops.py"], ["src/vibqa/web/ops.py"])[0] is True


def test_ops_store_leases_dedupe_and_receipt_gates(tmp_path: Path) -> None:
    store = OpsStore(tmp_path / "ops.sqlite", pool_root=tmp_path / "pool")
    leases = store.list_leases()
    assert len(leases) == 6

    # Disjoint write_scope leases on viblivion-qa succeed; overlapping scope is rejected
    l1 = store.acquire_lease("qa-claude-1", owner="claude-opus", write_scope=["src/vibqa/play/**"])
    assert l1["status"] == "leased"

    with pytest.raises(RuntimeError, match="write_scope overlap"):
        store.acquire_lease("qa-codex-1", owner="codex-sol", write_scope=["src/vibqa/play/duel.py"])

    l2 = store.acquire_lease("qa-codex-1", owner="codex-sol", write_scope=["src/vibqa/web/**"])
    assert l2["status"] == "leased"

    # Forbid leasing ISSUE_TRACKER.md inside worktrees
    with pytest.raises(ValueError, match="ISSUE_TRACKER.md"):
        store.acquire_lease("qa-codex-scen", owner="codex", write_scope=["docs/ISSUE_TRACKER.md"])

    store.release_lease("qa-claude-1", owner="claude-opus")
    store.release_lease("qa-codex-1", owner="codex-sol")

    # Work-order deduplication
    w1 = store.enqueue_work_order(
        queue="queue:engineering",
        kind="CRASH_DETECTED",
        dedupe_key="Oblivion64+0x6b1ac",
        title="Quit crash in NiD3DPass",
    )
    w2 = store.enqueue_work_order(
        queue="queue:engineering",
        kind="CRASH_DETECTED",
        dedupe_key="Oblivion64+0x6b1ac",
        title="Quit crash in NiD3DPass duplicate",
    )
    assert w1["id"] == w2["id"] and w2["deduplicated"] is True and w2["hit_count"] == 2

    # An incident that has its issue is counted there, until another build shows it again
    def incident(**more):
        return store.record_raw_incident(
            source="planner", kind="engine_bug", summary="s", dedupe_key="k", **more)

    first = incident()
    store.mark_incident(first["id"], status="promoted", promoted_issue_id="G-214")
    again = incident()
    assert again["id"] == first["id"] and again["hit_count"] == 2 and again["status"] == "promoted"
    on_build = incident(build_id=407)
    assert on_build["id"] != first["id"]
    store.mark_incident(on_build["id"], status="promoted", promoted_issue_id="G-214")
    assert incident(build_id=407)["id"] == on_build["id"] and incident(build_id=408)["id"] != on_build["id"]

    # AI-1063: cell-independent quest engine_bug keys deduplicate against promoted legacy cell-scoped rows
    legacy_paranoia = store.record_raw_incident(
        source="planner",
        kind="engine_bug",
        summary="Legacy cell-scoped G-214.",
        dedupe_key="planner:engine_bug:00012F54:The Lady of Paranoia",
    )
    store.mark_incident(legacy_paranoia["id"], status="promoted", promoted_issue_id="G-214")
    quest_scoped = store.record_raw_incident(
        source="planner",
        kind="engine_bug",
        summary="Quest-scoped G-214.",
        dedupe_key="planner:engine_bug:quest:130:The Lady of Paranoia",
    )
    assert quest_scoped["id"] == legacy_paranoia["id"]
    assert quest_scoped["status"] == "promoted" and quest_scoped["hit_count"] == 2

    # Claim + Layer-3 receipt verification
    claimed = store.claim_work_order(owner="agy-fixer", queue="queue:engineering", slot_name="vib-fix-1")
    assert claimed is not None and "VIBQA OPS CLAIM HEADER" in claimed["situational_header"]

    with pytest.raises(ValueError, match="missing required field"):
        store.complete_work_order(w1["id"], {"fork_pr_url": "https://github.com/gnarlyman/viblivion/pull/92"})

    cfg = SimpleNamespace(repo_root=tmp_path, artifacts_root=tmp_path / "var")
    issue_md = tmp_path / "docs" / "issues" / "G-210" / "README.md"
    issue_md.parent.mkdir(parents=True, exist_ok=True)
    issue_md.write_text("# G-210\n", encoding="utf-8")

    done = store.complete_work_order(
        w1["id"],
        {
            "fork_pr_url": "https://github.com/gnarlyman/viblivion/pull/92",
            "repro_verified": True,
            "pe_audit_ok": True,
            "issue_id": "G-210",
        },
        cfg=cfg,  # type: ignore[arg-type]
    )
    assert done["status"] == "done"

    # Build certification publishes certified_build.json
    bg = store.enqueue_work_order(
        queue="queue:scenarios-and-gates",
        kind="BUILD_READY",
        title="Certify build 393",
    )
    store.complete_work_order(
        bg["id"],
        {
            "build_id": 393,
            "verdict": "CERTIFIED",
            "sweep_summary": "350 scenarios clean",
            "capabilities": ["mod_overlay", "obse_wave4"],
        },
        cfg=cfg,  # type: ignore[arg-type]
    )
    cert = json.loads(certified_build_file(cfg).read_text(encoding="utf-8"))  # type: ignore[arg-type]
    assert cert["build_id"] == 393 and "obse_wave4" in cert["capabilities"]


def test_issue_tracker_atomic_markdown_create_and_update(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir(parents=True)
    (docs / "ISSUE_TRACKER.md").write_text(
        "# `viblivion` Differential QA Issue Tracker\n\n"
        "## Open Game Issues (2)\n\n"
        "| ID | Domain | Status | Summary | Refs & Assets |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n"
        "| **[G-208](issues/G-208/README.md)** | Game | **OPEN** | Autosave buffer overrun | `s_g208` |\n"
        "| **[G-209](issues/G-209/README.md)** | Game Issue | **OPEN** | Other bug | - |\n",
        encoding="utf-8",
    )
    mgr = IssueTrackerManager(tmp_path, lock_path=tmp_path / "tracker.lock")
    assert mgr.next_free_id("G") == "G-210"

    created = mgr.create_issue(
        prefix="G",
        title="Test atomic tracker creation",
        domain="Game Issue (`viblivion`)",
        summary="Null check missing in test",
        refs="fork #99",
        commit_and_push=False,
    )
    assert created["id"] == "G-210"
    assert (docs / "issues" / "G-210" / "README.md").is_file()
    assert "## Open Game Issues (3)" in (docs / "ISSUE_TRACKER.md").read_text(encoding="utf-8")

    mgr.update_issue(
        "G-210",
        status="**FIXED**",
        refs_add="new-coke/viblivion#180",
        append_markdown="## Verification\n\nVerified clean.",
        cross_out=True,
        commit_and_push=False,
    )
    item = mgr.get_issue("G-210")
    assert item is not None and item["row"]["resolved"] is True
    assert "Verification" in item["readme_markdown"]


def test_career_build_rollover_canary_rollback_and_append_only_mods(tmp_path: Path) -> None:
    state = career.fresh("hero", "knight", 385)
    state["node"] = "hero_001_t100"

    # Append-only mod manifest
    career.append_mods(
        state,
        [{"name": "Unofficial_Oblivion_Patch", "version": "3.5.8"}],
        required_capabilities=["mod_overlay", "obse_wave3"],
    )
    sha1 = state["mod_manifest_sha"]
    assert len(sha1) == 16

    with pytest.raises(ValueError, match="removing or reordering"):
        career.validate_mod_manifest_transition(state["mod_manifest"], [])

    # Build lacking required capabilities is skipped
    assert (
        career.apply_certified_build_rollover(state, target_build_id=390, build_capabilities=["mod_overlay"])
        is False
    )
    assert state["build_id"] == 385

    # Build meeting capabilities rolls forward at checkpoint
    assert (
        career.apply_certified_build_rollover(
            state, target_build_id=393, build_capabilities=["mod_overlay", "obse_wave3", "obse_wave4"]
        )
        is True
    )
    assert state["build_id"] == 393

    # 2 consecutive zero-save crashes trigger automatic canary rollback + ops work order
    ops_db = tmp_path / "ops.sqlite"
    assert career.check_post_swap_canary(state, {"nodes": []}, ops_db=ops_db) is False
    assert state["build_id"] == 393
    assert career.check_post_swap_canary(state, {"nodes": []}, ops_db=ops_db) is True
    assert state["build_id"] == 385
    assert state["node"] == "hero_001_t100"
    orders = OpsStore(ops_db).list_work_orders(queue="queue:engineering")
    assert len(orders) == 1 and "SAVE_LOAD_REGRESSION" in orders[0]["title"]

    # Forking a career onto a modded branch preserves parent untouched
    career.save(career.folder(tmp_path, "hero"), state)
    forked = career.fork_career(
        tmp_path,
        "hero",
        "hero_modded",
        add_mods=[{"name": "Blockhead", "version": "11.1"}],
    )
    assert len(forked["mod_manifest"]) == 2
    assert len(career.load(career.folder(tmp_path, "hero"))["mod_manifest"]) == 1


def test_planner_suspected_issue_schema_and_parser() -> None:
    schema = codex_driver.closed_schema(minds.closed_plan())
    assert "suspected_issue" in schema["properties"]
    assert schema["required"][-1] == "steps"

    reply = {
        "strategy": "Try another merchant.",
        "steps": [{"action": {"type": "travel", "query": "Chorrol"}, "why": "Buy spells."}],
        "suspected_issue": {
            "kind": "engine_bug",
            "summary": "Orok refused Gather Clues despite disposition 82.",
            "ref": "00033954",
        },
    }
    parsed = pilot.read_plan(reply)
    issue = pilot.read_suspected_issue(reply)
    assert parsed is not None and len(parsed[0].steps) == 1
    assert issue == {
        "kind": "engine_bug",
        "summary": "Orok refused Gather Clues despite disposition 82.",
        "ref": "00033954",
    }


def test_chat_stream_parsers_and_ops_api_routes(tmp_path: Path) -> None:
    acc_text: list[str] = []
    acc_thoughts: list[str] = []
    tools: list[dict] = []
    usage: dict = {}

    sid = LeadChatCoordinator._consume_stream_line(
        "codex",
        json.dumps({"type": "thread.started", "thread_id": "thr_abc123"}),
        acc_text=acc_text,
        acc_thoughts=acc_thoughts,
        tool_calls=tools,
        usage=usage,
    )
    assert sid == "thr_abc123"
    LeadChatCoordinator._consume_stream_line(
        "codex",
        json.dumps(
            {"type": "item.completed", "item": {"type": "agent_message", "text": "Build 393 is green."}}
        ),
        acc_text=acc_text,
        acc_thoughts=acc_thoughts,
        tool_calls=tools,
        usage=usage,
    )
    assert "".join(acc_text) == "Build 393 is green."

    cfg = AppConfig(
        repo_root=tmp_path,
        artifacts_root=tmp_path / "var",
        game_dir=tmp_path / "game",
        retail_exe=tmp_path / "game" / "Oblivion.exe",
        standins_dir=tmp_path / "standins",
        viblivion_repo=tmp_path / "viblivion",
    )
    (tmp_path / "scenarios").mkdir(parents=True, exist_ok=True)
    (tmp_path / "scenarios" / "index.json").write_text('{"scenarios": []}', encoding="utf-8")
    app = create_app(cfg)
    with TestClient(app) as client:
        ov = client.get("/api/ops/overview").json()
        assert len(ov["leads"]) == 3
        assert len(ov["leases"]) == 6
        assert ov["gpu_slots"]["cap"] == 12

        # `/ticket` command creates a work order with 0 LLM tokens
        res = client.post(
            "/api/ops/chat/agy-lead/send",
            json={"text": "/ticket Fix G-208 16-bit SaveGame buffer size", "context": {"route": "compare"}},
        )
        assert res.status_code == 200
        assert res.json()["ticket"]["queue"] == "queue:engineering"


def test_agy_headless_command_and_stream_json_protocol() -> None:
    from vibqa.ops.chat_harness import resolve_agy_model_slug

    slug, eff = resolve_agy_model_slug("Gemini Carbon (High)", "xhigh")
    assert slug == "gemini-4-carbon-high" and eff == ""
    slug2, eff2 = resolve_agy_model_slug("Gemini Carbon (High)", "medium")
    assert slug2 == "gemini-4-carbon-medium" and eff2 == ""

    cmd, stdin_payload = LeadChatCoordinator._build_command(
        harness="agy",
        exe="agy.exe",
        model="Gemini Carbon (High)",
        effort="high",
        native_session_id="204c8e74-c6fb-49ae-bce5-ed6e07f63c16",
        prompt="Status report",
        extra_dirs=[],
    )
    assert "--print" not in cmd and "-p" not in cmd
    assert "--input-format" in cmd and "--output-format" in cmd
    assert "--model" in cmd and cmd[cmd.index("--model") + 1] == "gemini-4-carbon-high"
    assert "--conversation" in cmd
    parsed_stdin = json.loads(stdin_payload.strip())
    assert parsed_stdin == {"event": "user", "message": {"content": "Status report"}}

    acc_text: list[str] = []
    acc_thoughts: list[str] = []
    tools: list[dict] = []
    usage: dict = {}
    sid = LeadChatCoordinator._consume_stream_line(
        "agy",
        json.dumps({"event": "init", "conversation_id": "conv-123", "init": {"cwd": "."}}),
        acc_text=acc_text,
        acc_thoughts=acc_thoughts,
        tool_calls=tools,
        usage=usage,
    )
    assert sid == "conv-123"
    LeadChatCoordinator._consume_stream_line(
        "agy",
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-123",
                    "step_index": 1,
                    "state": "DONE",
                    "step_type": "tool",
                    "tool_name": "run_command",
                    "tool_info": {"name": "run_command", "parameters": {"CommandLine": "vibqa ops status"}},
                },
            }
        ),
        acc_text=acc_text,
        acc_thoughts=acc_thoughts,
        tool_calls=tools,
        usage=usage,
    )
    LeadChatCoordinator._consume_stream_line(
        "agy",
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-123",
                    "step_index": 2,
                    "state": "DONE",
                    "step_type": "agent_response",
                    "text_delta": "Queue is ready.",
                },
            }
        ),
        acc_text=acc_text,
        acc_thoughts=acc_thoughts,
        tool_calls=tools,
        usage=usage,
    )
    LeadChatCoordinator._consume_stream_line(
        "agy",
        json.dumps(
            {
                "event": "result",
                "result": {
                    "conversation_id": "conv-123",
                    "status": "SUCCESS",
                    "response": "Queue is ready.",
                    "usage": {"total_tokens": 42},
                },
            }
        ),
        acc_text=acc_text,
        acc_thoughts=acc_thoughts,
        tool_calls=tools,
        usage=usage,
    )
    assert "".join(acc_text) == "Queue is ready."
    assert len(tools) == 1 and tools[0]["name"] == "run_command" and tools[0]["status"] == "done"
    assert usage["total_tokens"] == 42


def test_bridge_service_telemetry_redacts_secrets(tmp_path: Path) -> None:
    import os as _os

    from vibqa.ops.quotas import read_bridge_and_stack_status

    state_dir = tmp_path / "bridge"
    state_dir.mkdir()
    (state_dir / "antigravity-host.json").write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "pid": _os.getpid(),
                "port": 51234,
                "generation": "00000000-0000-0000-0000-000000000001",
                "token": "a" * 32,
                "publishedAt": 1700000000000,
            }
        ),
        encoding="utf-8",
    )
    cli_srv = tmp_path / "cli-server.json"
    cli_srv.write_text(
        json.dumps(
            {
                "pid": _os.getpid(),
                "port": 59949,
                "csrfToken": "super-secret-csrf-token",
                "version": "1.6.4",
            }
        ),
        encoding="utf-8",
    )

    info = read_bridge_and_stack_status(
        state_dir_override=state_dir,
        cli_server_json_override=cli_srv,
        check_ports=False,
    )
    bridge = info["bridge"]
    assert bridge["service_task"] == "viblivion-qa-bridge"
    assert bridge["host_live"] is True
    assert bridge["host_pid"] == _os.getpid()
    assert bridge["host_port"] == 51234
    assert bridge["agy_server_live"] is True
    assert bridge["agy_server_port"] == 59949
    dumped = json.dumps(bridge)
    assert "super-secret-csrf-token" not in dumped
    assert "a" * 32 not in dumped


def test_ops_peer_message_envelope_and_anti_loop_guards() -> None:
    import pytest as _pytest

    from vibqa.ops.cli_handlers import format_ops_peer_envelope

    tgt, payload = format_ops_peer_envelope(
        target_lead="@agy-lead",
        sender="@codex-lead",
        text="Build #393 gate passed 113/113 scenarios.",
    )
    assert tgt == "agy-lead"
    assert payload["context"]["peer_from"] == "@codex-lead"
    assert "Collaborator Update from @codex-lead" in payload["text"]
    assert "do NOT send a thank-you/ack reply" in payload["text"]

    with _pytest.raises(ValueError, match="self-message"):
        format_ops_peer_envelope(target_lead="agy-lead", sender="@agy-lead", text="hi")


def test_coordinator_reconciles_orphaned_turns_on_restart(tmp_path: Path) -> None:
    store = OpsStore(tmp_path / "ops.sqlite")
    msg = store.add_chat_message(
        lead_id="agy-lead", role="assistant", content="Compiling build...", status="streaming"
    )
    store.update_chat_lead("agy-lead", status="running", active_turn_id=msg["id"])

    coord = LeadChatCoordinator(store, workdir=tmp_path, auto_drain_queued=False)
    assert coord is not None
    lead = store.get_chat_lead("agy-lead")
    assert lead is not None and lead["status"] == "idle" and lead["active_turn_id"] is None
    msgs = store.list_chat_messages("agy-lead")
    assert msgs[-1]["status"] == "interrupted"
    assert "Interrupted by chat service restart" in msgs[-1]["content"]


def test_wait_for_vibqa_jobs_and_orchestrator_default(tmp_path: Path) -> None:
    from vibqa.db import Database
    from vibqa.ops.cli_handlers import wait_for_vibqa_jobs

    store = OpsStore(tmp_path / "ops.sqlite")
    agy = store.get_chat_lead("agy-lead")
    assert agy is not None and agy["model"] == "Orchestrator (Carbon)"

    db = Database(tmp_path / "vibqa.sqlite")
    db.init_schema()
    jid = db.enqueue_job("run_ab", {"scenario": "s_look_around"})
    timed_out = wait_for_vibqa_jobs(db, job_ids=[jid], timeout_s=0.1, poll_s=0.03)
    assert timed_out["timed_out"] is True and timed_out["pending_count"] == 1

    with db.connect() as conn:
        conn.execute("UPDATE jobs SET status='done' WHERE id=?", (jid,))
    done = wait_for_vibqa_jobs(db, job_ids=[jid], timeout_s=1.0, poll_s=0.03)
    assert done["ok"] is True and done["timed_out"] is False
    assert done["jobs"][0]["status"] == "done"




