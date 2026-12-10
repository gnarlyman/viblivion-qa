# ~~H-30 (`P3`): `vibqa serve` Idle CPU Burn~~

| Field | Value |
|---|---|
| **ID** | `H-30` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | `vibqa serve` Idle CPU Burn |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Idle `vibqa serve` used about `0.4–0.5` core because the WebUI's 10s status poll (`app.js:209`) calls `/api/overview` (`5.7s`). Of that, `5.4s` was `list_ledger(status="NEW_DIFF")`, which runs 2 correlated subqueries per signature over `run_observations` (`11,691` rows) with no `signature_id` index (full `SCAN`). Added `idx_observations_signature ON run_observations(signature_id, id DESC)`. Result: `list_ledger` `5378 -> 9 ms`, `overview_summary` `6659 -> 15 ms`, `/api/overview` `5719 -> 379 ms`, serve CPU `15.3 -> 0.7` CPU-s per `30s`

## Evidence & References

[db.py:116](../../../src/vibqa/db.py#L116), [db.py:916-960](../../../src/vibqa/db.py#L916-L960)

## Detailed Notes (Section D2 — Open Harness / QA / Oracle Items (`H-21`..`H-30`, Strictly in `viblivion-qa`))

- ~~**H-30 (`P3`): `vibqa serve` Idle CPU Burn**~~ — **RESOLVED IN `viblivion-qa`**:
  - **Symptom:** `vibqa serve --port 8770 --no-worker` (PID `17452`) accumulated `20,734` CPU-seconds between 2026-12-06 17:08 and 2026-12-07 08:00 local and was using `5.1` CPU-s per `10s` with no runs active.
  - **Cause:** the WebUI status poll (`app.js:209`, every `10s`) requests `/api/overview`, which took `5.7s`. Of that, `5.4s` was `Database.list_ledger(status="NEW_DIFF")` ([db.py:916-960](../../../src/vibqa/db.py#L916-L960)). For each of `2,114` signatures it runs 2 correlated `ORDER BY id DESC LIMIT 1` subqueries on `run_observations` (`11,691` rows), and the only index was `(run_id, id DESC)`, so the query plan was a full `SCAN ro` per lookup.
  - **Fix:** added `idx_observations_signature ON run_observations(signature_id, id DESC)` to the schema ([db.py:116](../../../src/vibqa/db.py#L116)). `init_schema()` applied it to the live DB in `11 ms`.
  - **Verified (2026-12-07):**

    | Measurement | Before | After |
    | --- | ---: | ---: |
    | `list_ledger(NEW_DIFF)` | `5378 ms` | `9 ms` |
    | `overview_summary()` | `6659 ms` | `15 ms` |
    | `GET /api/overview` | `5719 ms` | `379 ms` |
    | Serve CPU, idle, 1 client tab | `5.1` CPU-s / `10s` | `0.7` CPU-s / `30s` |

---
