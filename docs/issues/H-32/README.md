# ~~H-32 (`P2`): Job Queue Unused by Agents, Sweeps Invisible on Queue Page, Broken `Finished` Count~~

| Field | Value |
|---|---|
| **ID** | `H-32` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | Job Queue Unused by Agents, Sweeps Invisible on Queue Page, Broken `Finished` Count |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

The `jobs` table has held `19` jobs ever (none since 2026-12-07 00:56Z), against `1,221` runs: agents drive all work through CLI `vibqa sweep` / `run-*`, which never touch the queue. The Queue page (`views/live.js`) therefore shows sweeps only as loose "Direct run" rows, with no batch progress, totals or ETA. The `Finished` tile counts the page's own fetch window (`/api/jobs?limit=400` + `/api/runs?limit=200`, minus failures: always about `216`), not real totals. "Re-diff stored runs" says "No Retail runs" because the newest 200 runs are all viblivion. The subtitle still says the worker runs one job at a time

## Evidence & References

[views/live.js:115-303](../../../src/vibqa/web/static/views/live.js#L115-L303), [api.js:474-499](../../../src/vibqa/web/static/api.js#L474-L499)

## Detailed Notes (Section D2 — Open Harness / QA / Oracle Items (`H-21`..`H-30`, Strictly in `viblivion-qa`))

- ~~**H-32 (`P2`): Job Queue Unused by Agents, Sweeps Invisible on Queue Page, Broken `Finished` Count**~~ — **RESOLVED IN `viblivion-qa`**:
  - **Batches table:** new `batches` table ([db.py](../../../src/vibqa/db.py) `create_batch` / `update_batch` / `finish_batch` / `list_batches`). `vibqa sweep` and `compare-builds` record themselves through `_BatchTracker` ([cli.py](../../../src/vibqa/cli.py)):
    - total, finished and failed counts, the last item, and the settings;
    - a `10s` heartbeat, so a killed process shows as `stalled` after `90s`;
    - an end status of `done`, `failed` or `interrupted`;
    - a `batch_progress` SSE event per update.
  - **API:** `GET /api/batches?hours=24` returns the batches plus `activity_counts()`, which are real totals over the window (runs by engine and status, jobs, comparisons).
  - **Queue page ([views/live.js](../../../src/vibqa/web/static/views/live.js)):**
    - New **Batches** card with progress bar, ETA, settings and recent batches.
    - The `Finished · 24h` / `Failed · 24h` tiles now use the real counts.
    - The re-diff form fetches Retail and viblivion runs separately, so it lists Retail runs again.
    - The subtitle no longer says one job at a time.
    - Live run cards for shim runs (no frame counter while running) show progress by shots instead of a stuck `frame 0 · 0%` ([api.js](../../../src/vibqa/web/static/api.js) `liveProgress`).
  - **Why agents never used the queue:** the queue is asynchronous, but agents need results within their session, so they use the CLI. Rather than forcing CLI work through the queue, CLI batches are now made visible.
    - **Queue capacity:** the queue is now usable for parallel background work (`serve --workers N`, `H-27`).
    - **Agent guidance:** covered in `AGENTS.md` §3.
  - **Verified in Chromium (2026-12-07):** during sweep batch `#2`, the page showed "0 / 8 finished · 4 Retail / 8 vib / 4 compare · weather sync", live cards at `78%` / `50%` by shots, and batch `#1` in history (`8/8`, `30s`). Afterwards, both batches were `done 8/8` and `Finished · 24h` rose `585 -> 592`. No page errors at 1366 or 1600 px.
  - **Tests:** `test_batches_report_stalled_and_activity_counts`, plus batch assertions in `test_sweep_longest_first_and_compare_off_the_viblivion_slot`.
