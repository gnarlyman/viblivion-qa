# ~~H-37: QA Runner & Scripts — Queue `viblivion_run` Jobs Fell Back to a Stale Retail Golden~~

| Field | Value |
|---|---|
| **ID** | `H-37` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | QA Runner & Scripts — Queue `viblivion_run` Jobs Fell Back to a Stale Retail Golden |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`H-33` filtered stale goldens, but the worker's `viblivion_run` job still fell back to `retail_pool[0]` when nothing matched, so a queued run could be compared against a golden captured from an older script or other stand-ins. It now picks only goldens with current inputs (exact settings fingerprint first). With none, it runs but skips the auto-compare and logs why.

## Evidence & References

`worker.py`; `test_worker_heartbeats_and_scenario_ab_test`
