# H-182: Uncommitted Scenario Edits Leak Into Concurrent Sweeps

| Field | Value |
|---|---|
| **ID** | `H-182` |
| **Domain** | Harness / QA Runner & Scripts (process) |
| **Category / Title** | Uncommitted Scenario Edits Leak Into Concurrent Sweeps |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Sweeps read `scenarios/` from the shared working tree, so one session's uncommitted script edit is run (and its golden captured) by another session's sweep; e.g. Retail R#6099 on build 78 used the in-progress vampire script (it matched R#6093 at 100%, so no harm this time). Two sessions also edit `index.json` at once. Fix: edit scenarios in a separate worktree, or have sweeps refuse scenarios whose script differs from HEAD unless `--allow-dirty` is given.
