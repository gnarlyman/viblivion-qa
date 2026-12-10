# H-140: Worktree Sweeps Can Run Stale Scenario Scripts

| Field | Value |
|---|---|
| **ID** | `H-140` |
| **Domain** | Harness / process |
| **Category / Title** | Worktree Sweeps Can Run Stale Scenario Scripts |
| **Status** | **OPEN (process)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

The H-134 seed-match worktree (`cleanqa_h134` at `ddeee78`) predates the H-131 fix, so its `s_actor_script_cmds` runs (e.g. V#4825, 89.87) still use `ff0008ff` and fail. Also, sweeps sync the shared DB `scenarios` row from whichever tree they run in, so the main-tree server and worktree sweeps re-sync each other's script sha back and forth. Mitigation: update worktrees to the branch HEAD before each sweep, and report the tree sha in every sweep report. A guard could refuse a sweep whose script sha doesn't match the DB's latest golden for that scenario unless asked.
