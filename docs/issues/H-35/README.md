# ~~H-35: QA Runner & Scripts — Batch Progress Counts Written Out of Order~~

| Field | Value |
|---|---|
| **ID** | `H-35` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | QA Runner & Scripts — Batch Progress Counts Written Out of Order |
| **Status** | **RESOLVED IN `viblivion-qa` (`69d1141`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`_BatchTracker.item_finished` computed counts under a lock but wrote them after releasing it, and swallowed write errors. Two items finishing together could store a stale count. This is the likely cause of the rare `test_sweep_longest_first_and_compare_off_the_viblivion_slot` failure (`(3, 2, 1)` assertion; seen once under 8-game load). Writes now happen under the lock, and counts are rewritten on exit. The test passed 8/8 under load afterwards, but the original failure was rare.

## Evidence & References

`cli.py` `_BatchTracker`
