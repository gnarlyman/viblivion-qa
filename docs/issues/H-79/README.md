# ~~H-79: Retail Oracle — `exit_frame` / `shot_frames` Not in the Capture Fingerprint~~

| Field | Value |
|---|---|
| **ID** | `H-79` |
| **Domain** | Harness / QA |
| **Category / Title** | Retail Oracle — `exit_frame` / `shot_frames` Not in the Capture Fingerprint |
| **Status** | ~~**FIXED in `52aa598`**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`exit_frame` decides when Retail types the end save and quits, `shot_frames` which shots it takes; both live in `index.json`, so changing them reused stale goldens (`s_water_swim_horse` exit 3857 → 3990 reused `R#3178`, two sweeps at 61.28). The fingerprint now records a `schedule` hash; goldens captured before it stay current unless their scenario's schedule changed since (`_SCHEDULE_CHANGED_SINCE_LEGACY`); test `test_schedule_change_makes_golden_stale`. The next sweep captured a new golden: 71.28 / 71.28.
