"""Multi-agent operations plane for viblivion + viblivion-qa.

Provides:
- `store`: WAL SQLite work-order queues, reusable worktree pool leases, raw-incident noise gate,
  schema-verified completion receipts, and chat/SSE event persistence (`ops.sqlite`).
- `tracker`: Mutex-locked deterministic Markdown reader/writer + atomic git commit/push for
  `docs/ISSUE_TRACKER.md` and `docs/issues/<ID>/README.md` on `viblivion-qa:main`.
- `quotas`: 5-pool live subscription quota reader, circuit-breaker routing, and PR-stack/bridge status.
- `chat_harness`: Headless (`CREATE_NO_WINDOW`) bidirectional JSON streaming adapters for
  Antigravity (`agy`), Claude Code (`claude`), and Codex (`codex`) Lead sessions + worker peek.
"""

from __future__ import annotations

from vibqa.ops.store import DEFAULT_POOL_ROOT, POOL_SLOTS, VALID_QUEUES, OpsStore, ops_db_path

__all__ = [
    "DEFAULT_POOL_ROOT",
    "POOL_SLOTS",
    "VALID_QUEUES",
    "OpsStore",
    "ops_db_path",
]
