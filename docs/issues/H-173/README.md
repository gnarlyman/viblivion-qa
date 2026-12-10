# H-173: `s_water_swim_horse` Retail Goldens With Identical Inputs Split Into Two Outcomes From f3932

| Field | Value |
|---|---|
| **ID** | `H-173` |
| **Domain** | Harness / Retail Oracle (determinism) |
| **Category / Title** | `s_water_swim_horse` Retail Goldens With Identical Inputs Split Into Two Outcomes From f3932 |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

R#5506 = R#5388 and R#5491 = R#5822 (same inputs), differing in player position from f3932 (the ride). New goldens R#5821/R#5822 are now the newest current, so sweeps may switch this scenario's golden to the other outcome; one `s_water_swim_horse` comparison is not a verdict (H-31). Related: H-154 (the ride is partly random), H-166 (`--golden-from` pins goldens).
