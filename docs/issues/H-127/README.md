# ~~H-127: A Run Whose Process Dies Stays `running` Forever~~

| Field | Value |
|---|---|
| **ID** | `H-127` |
| **Domain** | Harness / QA Runner & Scripts / WebUI |
| **Category / Title** | A Run Whose Process Dies Stays `running` Forever |
| **Status** | ~~**FIXED (harness)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Reported by the user: `s_water_swim_horse` V#2863 (build 52, started 2026-12-08T07:47Z) showed as running on the Board and Queue for about 12 hours. It had died 15 s in with 0/8 shots and no Oblivion process left. Batches already get a `stalled` state, but single runs have no liveness check, so an orphaned row stays `running`, counts toward "active", and shows a live tile forever. Closed by hand on 2026-12-08 with `finish_run(status='cancelled')` and a note. Fix: record the owning process (pid plus start time, or a heartbeat) on each running run; have the server and sweep treat a run as orphaned when that process is gone or the heartbeat is stale, mark it `cancelled` with a note, and show it as such in the WebUI. **Fix:** each run records its owner process in the new `runs.owner_pid` / `owner_started` columns (pid plus OS creation time, guarded `ALTER`, written by `create_run`; `src/vibqa/procinfo.py`). `db.reap_orphaned_runs()` sets a `running` row to `cancelled`, with `stuck_warning="orphaned: …"` and `summary.orphaned=true`, when its owner pid is gone or was reused (different creation time). A live owner is never reaped, and an unknown state counts as alive. Rows with no owner (older code) are reaped 3 h after they started. It runs at server startup, every 60 s in the server, at worker start, and at each sweep or compare-builds start, and emits `run_finished`. The Board and `/api/active` drop reaped runs; Queue History shows them as Cancelled with the note; Runs and Compare tag them "orphaned". Verified: `tests/test_run_reaper.py` (11 tests), full pytest 246 passed, ruff clean, Playwright check of overview/live/runs on the real DB and on a scratch DB with a seeded orphan. Note: the other session's sweeps loaded this code from the shared tree before commit, so the real DB already has the columns, and its live runs record owners.
