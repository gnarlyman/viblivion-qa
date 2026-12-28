"""CLI subcommand handlers for `vibqa tracker`, `vibqa lease`, and `vibqa ops`."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.ops.quotas import read_bridge_and_stack_status, read_quota_snapshot
from vibqa.ops.store import VALID_QUEUES, OpsStore, certified_build_file, ops_db_path
from vibqa.ops.tracker import VALID_PREFIXES, IssueTrackerManager

DEFAULT_MAIN_QA_REPO = Path(r"C:\Users\mschon\repos\viblivion-qa")


def resolve_main_qa_repo(cfg: AppConfig) -> Path:
    """Always target the canonical main `viblivion-qa` checkout for `ISSUE_TRACKER.md` writes."""
    if DEFAULT_MAIN_QA_REPO.is_dir() and (DEFAULT_MAIN_QA_REPO / "docs" / "ISSUE_TRACKER.md").is_file():
        return DEFAULT_MAIN_QA_REPO
    return cfg.repo_root


def register_ops_subparsers(sub: Any) -> None:
    # ---- vibqa tracker -------------------------------------------------------------------------
    p_tr = sub.add_parser(
        "tracker",
        help="Single-writer atomic Markdown Issue Tracker (docs/ISSUE_TRACKER.md + docs/issues/<ID>/)",
    )
    tr_sub = p_tr.add_subparsers(dest="tracker_cmd", required=True)

    p_tr_s = tr_sub.add_parser("search", help="Search open/resolved issues in ISSUE_TRACKER.md")
    p_tr_s.add_argument("query", nargs="?", default="", help="Substring search query")
    p_tr_s.add_argument("--prefix", choices=VALID_PREFIXES, default="", help="Filter by ID prefix")
    p_tr_s.add_argument("--open-only", action="store_true", help="Exclude crossed-out resolved rows")
    p_tr_s.add_argument("--limit", type=int, default=30)

    p_tr_g = tr_sub.add_parser("get", help="Read an issue's tracker row and full docs/issues/<ID>/README.md")
    p_tr_g.add_argument("issue_id", help="Issue ID (e.g. G-208, AI-807, H-520)")

    p_tr_c = tr_sub.add_parser(
        "create", help="Atomically mint next ID, write README.md + row, and commit+push on main"
    )
    p_tr_c.add_argument("--prefix", required=True, choices=VALID_PREFIXES)
    p_tr_c.add_argument("--title", required=True)
    p_tr_c.add_argument("--domain", required=True)
    p_tr_c.add_argument("--status", default="**OPEN**")
    p_tr_c.add_argument("--summary", default="")
    p_tr_c.add_argument("--refs", default="-")
    p_tr_c.add_argument(
        "--readme-file", type=Path, default=None, help="Path to full Markdown file (`-` for stdin)"
    )
    p_tr_c.add_argument(
        "--no-push", action="store_true", help="Write locally without git commit/push (for tests)"
    )
    p_tr_c.add_argument(
        "--enqueue", choices=[*VALID_QUEUES, ""], default="", help="Optional work-order queue"
    )

    p_tr_u = tr_sub.add_parser("update", help="Atomically update an existing issue row/README on main")
    p_tr_u.add_argument("issue_id")
    p_tr_u.add_argument("--status", default=None)
    p_tr_u.add_argument("--summary", default=None)
    p_tr_u.add_argument("--refs-add", default=None)
    p_tr_u.add_argument(
        "--append-file", type=Path, default=None, help="Markdown file to append (`-` for stdin)"
    )
    p_tr_u.add_argument("--cross-out", action="store_true", help="Mark issue resolved (`~~...~~`)")
    p_tr_u.add_argument("--no-push", action="store_true")

    # ---- vibqa lease ---------------------------------------------------------------------------
    p_ls = sub.add_parser(
        "lease", help="Manage reusable worktree pool (`pool/*`) and `write_scope` path leases"
    )
    ls_sub = p_ls.add_subparsers(dest="lease_cmd", required=True)

    ls_sub.add_parser("list", help="List all 6 reusable worktree pool slots and active leases")

    p_ls_a = ls_sub.add_parser("acquire", help="Acquire a worktree slot + disjoint write_scope lease")
    p_ls_a.add_argument("slot_name", help="Slot name (e.g. vib-fix-1, qa-claude-1, qa-codex-1)")
    p_ls_a.add_argument("--owner", required=True, help="Agent / role identifier")
    p_ls_a.add_argument("--model", default="")
    p_ls_a.add_argument("--branch", default="")
    p_ls_a.add_argument("--scope", action="append", default=[], help="Repeatable relative glob write_scope")
    p_ls_a.add_argument("--ticket-id", type=int, default=None)
    p_ls_a.add_argument("--ttl-min", type=int, default=120)

    p_ls_r = ls_sub.add_parser("release", help="Release a leased worktree slot")
    p_ls_r.add_argument("slot_name")
    p_ls_r.add_argument("--owner", default=None)
    p_ls_r.add_argument("--force", action="store_true")

    # ---- vibqa ops -----------------------------------------------------------------------------
    p_ops = sub.add_parser("ops", help="Multi-team work orders, completion receipts, quotas, and rule sync")
    ops_sub = p_ops.add_subparsers(dest="ops_cmd", required=True)

    p_st = ops_sub.add_parser("status", help="Show multi-team queues, leases, quotas, and bridge status")
    p_st.add_argument("--refresh-quotas", action="store_true")

    p_enq = ops_sub.add_parser("enqueue", help="Enqueue a typed work order with automatic deduplication")
    p_enq.add_argument("--queue", required=True, choices=VALID_QUEUES)
    p_enq.add_argument("--kind", required=True)
    p_enq.add_argument("--title", required=True)
    p_enq.add_argument("--summary", default="")
    p_enq.add_argument("--dedupe-key", default="")
    p_enq.add_argument("--routing-tag", default="")
    p_enq.add_argument("--issue-id", default="")
    p_enq.add_argument("--priority", type=int, default=50)
    p_enq.add_argument("--scope", action="append", default=[])
    p_enq.add_argument("--payload-json", default="{}")

    p_clm = ops_sub.add_parser(
        "claim", help="Claim a work order + optional worktree lease and print situational header"
    )
    p_clm.add_argument("--owner", required=True)
    p_clm.add_argument("--ticket-id", type=int, default=None)
    p_clm.add_argument("--queue", choices=VALID_QUEUES, default=None)
    p_clm.add_argument("--slot", default="")
    p_clm.add_argument("--model", default="")
    p_clm.add_argument("--branch", default="")

    p_cmp = ops_sub.add_parser("complete", help="Verify schema receipt and mark work order done")
    p_cmp.add_argument("ticket_id", type=int)
    p_cmp.add_argument("--receipt-json", required=True, help="JSON string or `@path/to/receipt.json`")

    p_msg = ops_sub.add_parser(
        "message",
        help="Send a direct peer message to @agy-lead, @claude-lead, or @codex-lead via live #ops (:8770)",
    )
    p_msg.add_argument("target_lead", help="Target lead (agy-lead, claude-lead, codex-lead; @ optional)")
    p_msg.add_argument("--from", dest="sender", required=True, help="Sender lead ID (e.g. codex-lead)")
    p_msg.add_argument("--text", default="", help="Message body (or omit and pipe via --file -)")
    p_msg.add_argument("--file", type=Path, default=None, help="Path to message file (`-` for stdin)")
    p_msg.add_argument("--port", type=int, default=0, help="Override WebUI port (defaults to cfg.web_port)")

    p_wj = ops_sub.add_parser(
        "wait-jobs",
        help="Block in one CLI call until queued/running vibqa jobs finish (saves repeated LLM poll turns)",
    )
    p_wj.add_argument("job_ids", nargs="*", type=int, help="Explicit job IDs (or use --all-active)")
    p_wj.add_argument("--all-active", action="store_true", help="Wait for all currently queued/running jobs")
    p_wj.add_argument("--timeout", type=float, default=1800.0, help="Max wait seconds (default: 1800)")
    p_wj.add_argument("--poll-sec", type=float, default=3.0, help="SQLite poll interval (default: 3.0)")

    ops_sub.add_parser(
        "sync-rules", help="Verify/sync CLAUDE.md (`@AGENTS.md`) and global contract_sha headers"
    )


def _read_optional_markdown(path: Path | None) -> str:
    if path is None:
        return ""
    if str(path) == "-":
        return sys.stdin.read()
    return path.read_text(encoding="utf-8")


def handle_tracker_cmd(cfg: AppConfig, args: argparse.Namespace) -> int:
    mgr = IssueTrackerManager(
        resolve_main_qa_repo(cfg),
        lock_path=cfg.artifacts_root / "ops" / "tracker.lock",
    )
    if args.tracker_cmd == "search":
        rows = mgr.search(
            args.query,
            prefix=args.prefix,
            include_resolved=not bool(args.open_only),
            limit=args.limit,
        )
        print(json.dumps({"count": len(rows), "rows": rows}, indent=2))
        return 0

    if args.tracker_cmd == "get":
        item = mgr.get_issue(args.issue_id)
        if item is None:
            print(f"error: Issue {args.issue_id!r} not found", file=sys.stderr)
            return 1
        print(json.dumps(item, indent=2))
        return 0

    if args.tracker_cmd == "create":
        md = _read_optional_markdown(args.readme_file)
        created = mgr.create_issue(
            prefix=args.prefix,
            title=args.title,
            domain=args.domain,
            status=args.status,
            summary=args.summary,
            refs=args.refs,
            readme_markdown=md,
            commit_and_push=not bool(args.no_push),
        )
        if args.enqueue:
            store = OpsStore(ops_db_path(cfg))
            kind = "ENGINE_FIX" if args.prefix == "G" else "QA_TASK"
            wo = store.enqueue_work_order(
                queue=args.enqueue,
                kind=kind,
                title=f"{created['id']}: {args.title}",
                summary=args.summary or args.title,
                issue_id=created["id"],
                dedupe_key=f"issue:{created['id']}",
                payload={"github_permalink": created["github_permalink"]},
            )
            created["work_order_id"] = wo["id"]
        print(json.dumps(created, indent=2))
        return 0

    if args.tracker_cmd == "update":
        md = _read_optional_markdown(args.append_file)
        updated = mgr.update_issue(
            args.issue_id,
            status=args.status,
            summary=args.summary,
            refs_add=args.refs_add,
            append_markdown=md or None,
            cross_out=bool(args.cross_out),
            commit_and_push=not bool(args.no_push),
        )
        print(json.dumps(updated, indent=2))
        return 0
    return 2


def handle_lease_cmd(cfg: AppConfig, args: argparse.Namespace) -> int:
    store = OpsStore(ops_db_path(cfg))
    if args.lease_cmd == "list":
        print(json.dumps({"leases": store.list_leases()}, indent=2))
        return 0
    if args.lease_cmd == "acquire":
        lease = store.acquire_lease(
            args.slot_name,
            owner=args.owner,
            model=args.model,
            branch=args.branch,
            write_scope=args.scope or (),
            ticket_id=args.ticket_id,
            ttl_minutes=args.ttl_min,
        )
        print(json.dumps(lease, indent=2))
        return 0
    if args.lease_cmd == "release":
        lease = store.release_lease(args.slot_name, owner=args.owner, force=bool(args.force))
        print(json.dumps(lease, indent=2))
        return 0
    return 2


def handle_ops_cmd(cfg: AppConfig, args: argparse.Namespace) -> int:
    store = OpsStore(ops_db_path(cfg))
    main_db = Database(cfg.db_path)
    main_db.init_schema()

    if args.ops_cmd == "status":
        cert = None
        cf = certified_build_file(cfg)
        if cf.is_file():
            try:
                cert = json.loads(cf.read_text(encoding="utf-8"))
            except Exception:
                cert = None
        out = {
            "leases": store.list_leases(),
            "work_orders": store.list_work_orders(limit=30),
            "unreviewed_incidents": store.list_raw_incidents(status="unreviewed", limit=20),
            "certified_build": cert,
            "quotas": read_quota_snapshot(refresh=bool(args.refresh_quotas)),
            **read_bridge_and_stack_status(),
        }
        print(json.dumps(out, indent=2, default=str))
        return 0

    if args.ops_cmd == "enqueue":
        payload = json.loads(args.payload_json or "{}")
        wo = store.enqueue_work_order(
            queue=args.queue,
            kind=args.kind,
            title=args.title,
            summary=args.summary,
            dedupe_key=args.dedupe_key,
            routing_tag=args.routing_tag,
            issue_id=args.issue_id,
            priority=args.priority,
            write_scope=args.scope or (),
            payload=payload,
        )
        print(json.dumps(wo, indent=2))
        return 0

    if args.ops_cmd == "claim":
        active_gpu = len(main_db.active_runs() or ())
        cert_id = None
        cf = certified_build_file(cfg)
        if cf.is_file():
            try:
                cert_id = json.loads(cf.read_text(encoding="utf-8")).get("build_id")
            except Exception:
                pass
        claimed = store.claim_work_order(
            owner=args.owner,
            ticket_id=args.ticket_id,
            queue=args.queue,
            slot_name=args.slot,
            model=args.model,
            branch=args.branch,
            active_gpu_slots=active_gpu,
            certified_build_id=cert_id,
        )
        if claimed is None:
            print(json.dumps({"claimed": None}))
            return 1
        print(claimed["situational_header"], file=sys.stderr)
        print(json.dumps(claimed, indent=2))
        return 0

    if args.ops_cmd == "complete":
        raw_rec = str(args.receipt_json)
        if raw_rec.startswith("@"):
            raw_rec = Path(raw_rec[1:]).read_text(encoding="utf-8")
        receipt = json.loads(raw_rec)
        done = store.complete_work_order(
            args.ticket_id,
            receipt,
            cfg=cfg,
            main_db=main_db,
        )
        print(json.dumps(done, indent=2))
        return 0

    if args.ops_cmd == "message":
        res = send_ops_peer_message(
            cfg,
            target_lead=args.target_lead,
            sender=args.sender,
            text=args.text or _read_optional_markdown(args.file),
            port_override=args.port,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.ops_cmd == "wait-jobs":
        res = wait_for_vibqa_jobs(
            main_db,
            job_ids=list(args.job_ids or ()),
            all_active=bool(args.all_active),
            timeout_s=float(args.timeout),
            poll_s=float(args.poll_sec),
        )
        print(json.dumps(res, indent=2, default=str))
        return 0 if not res["timed_out"] else 1

    if args.ops_cmd == "sync-rules":
        res = sync_cross_harness_rules(cfg)
        print(json.dumps(res, indent=2))
        return 0
    return 2


def sync_cross_harness_rules(cfg: AppConfig) -> dict[str, Any]:
    """Ensure `CLAUDE.md` imports `@AGENTS.md` and report global `contract_sha` consistency."""
    claude_md = cfg.repo_root / "CLAUDE.md"
    if not claude_md.is_file() or "@AGENTS.md" not in claude_md.read_text(encoding="utf-8", errors="replace"):
        claude_md.write_text("@AGENTS.md\n", encoding="utf-8")

    agents_text = (
        (cfg.repo_root / "AGENTS.md").read_text(encoding="utf-8")
        if (cfg.repo_root / "AGENTS.md").is_file()
        else ""
    )
    qa_sha = hashlib.sha256(agents_text.encode("utf-8")).hexdigest()[:16]

    global_files = {
        "gemini": Path.home() / ".gemini" / "config" / "GEMINI.md",
        "claude": Path.home() / ".claude" / "CLAUDE.md",
        "codex": Path.home() / ".codex" / "AGENTS.md",
    }
    global_status = {}
    for k, p in global_files.items():
        if p.is_file():
            first = (p.read_text(encoding="utf-8", errors="replace").splitlines() or [""])[0]
            global_status[k] = {"exists": True, "header": first}
        else:
            global_status[k] = {"exists": False, "header": ""}
    return {"ok": True, "qa_contract_sha": qa_sha, "claude_md_synced": True, "globals": global_status}


VALID_LEAD_IDS = ("agy-lead", "claude-lead", "codex-lead")
MAX_PEER_MESSAGE_CHARS = 4000


def format_ops_peer_envelope(
    *, target_lead: str, sender: str, text: str
) -> tuple[str, dict[str, Any]]:
    """Validate and wrap a Lead-to-Lead `#ops` peer message with anti-ping-pong framing."""
    tgt = str(target_lead or "").strip().lstrip("@").lower()
    src = str(sender or "").strip().lstrip("@").lower()
    if tgt not in VALID_LEAD_IDS:
        raise ValueError(f"target_lead must be one of {VALID_LEAD_IDS}, got {target_lead!r}")
    if not src:
        raise ValueError("--from sender is required")
    if src == tgt:
        raise ValueError(f"Refusing self-message ({src!r} -> {tgt!r})")
    body = str(text or "").strip()
    if not body:
        raise ValueError("Peer message text must not be empty")
    if len(body) > MAX_PEER_MESSAGE_CHARS:
        raise ValueError(
            f"Peer message exceeds {MAX_PEER_MESSAGE_CHARS} chars ({len(body)}); "
            "pass file paths or ticket/run IDs instead of raw logs."
        )
    wrapped = (
        f"[Collaborator Update from @{src} — act only if actionable work is handed off; "
        f"do NOT send a thank-you/ack reply back unless delivering a new result]\n\n{body}"
    )
    payload = {
        "text": wrapped,
        "context": {
            "peer_from": f"@{src}",
            "label": f"Peer handoff from @{src}",
        },
    }
    return tgt, payload


def send_ops_peer_message(
    cfg: AppConfig,
    *,
    target_lead: str,
    sender: str,
    text: str,
    port_override: int = 0,
) -> dict[str, Any]:
    """Deliver a peer handoff to a `#ops` Lead tab (waking it if idle or steering when supported)."""
    tgt, payload = format_ops_peer_envelope(target_lead=target_lead, sender=sender, text=text)
    port = int(port_override or cfg.web_port or 8770)
    url = f"http://127.0.0.1:{port}/api/ops/chat/{tgt}/send"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"Ops chat relay HTTP {exc.code} from {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Ops WebUI server unreachable at {url}: {exc}") from exc

    return {
        "ok": True,
        "target_lead": tgt,
        "from": f"@{str(sender).strip().lstrip('@').lower()}",
        "queued": bool(data.get("queued")),
        "lead_status": (data.get("lead") or {}).get("status"),
        "message_id": (data.get("user_message") or {}).get("id"),
    }


def wait_for_vibqa_jobs(
    main_db: Database,
    *,
    job_ids: list[int] | None = None,
    all_active: bool = False,
    timeout_s: float = 1800.0,
    poll_s: float = 3.0,
) -> dict[str, Any]:
    """Block in Python until target `jobs` rows reach terminal state (avoiding multi-turn LLM polling)."""
    ids = sorted({int(x) for x in (job_ids or ()) if int(x) > 0})
    if not ids and not all_active:
        raise ValueError("Pass one or more job_ids or --all-active to `vibqa ops wait-jobs`")

    start = time.monotonic()
    deadline = start + max(1.0, float(timeout_s))
    step = max(0.05, float(poll_s))

    while True:
        with main_db.connect() as conn:
            if ids:
                placeholders = ",".join("?" for _ in ids)
                rows = [
                    dict(r)
                    for r in conn.execute(
                        f"SELECT id, kind, status, error FROM jobs WHERE id IN ({placeholders}) ORDER BY id",
                        tuple(ids),
                    ).fetchall()
                ]
            else:
                rows = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT id, kind, status, error FROM jobs "
                        "WHERE status IN ('queued', 'running') ORDER BY id"
                    ).fetchall()
                ]
        pending = [r for r in rows if r.get("status") in ("queued", "running")]
        if not pending:
            return {
                "ok": True,
                "timed_out": False,
                "elapsed_sec": round(time.monotonic() - start, 2),
                "jobs": rows,
            }
        if time.monotonic() >= deadline:
            return {
                "ok": False,
                "timed_out": True,
                "elapsed_sec": round(time.monotonic() - start, 2),
                "pending_count": len(pending),
                "jobs": rows,
            }
        time.sleep(min(step, max(0.05, deadline - time.monotonic())))

