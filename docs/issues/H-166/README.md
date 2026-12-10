# ~~H-166: Sweeps Silently Pick the Newest Current Retail Golden, Which Can Change Between Two Sweeps Being Compared~~

| Field | Value |
|---|---|
| **ID** | `H-166` |
| **Domain** | Harness / QA Runner & Scripts (golden selection) |
| **Category / Title** | Sweeps Silently Pick the Newest Current Retail Golden, Which Can Change Between Two Sweeps Being Compared |
| **Status** | ~~**FIXED (sweep side)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`s_havok_alchemy_traps` switched from R5531 to R5740 between the build 63 and `tol` sweeps because a determinism check captured a newer golden; they were identical this time. Builds compared across sweeps can therefore be scored against different goldens without notice. Fix: let `sweep` pin goldens (`--golden-from <report>`) and print the golden IDs used per scenario; `compare-builds` should prefer the same golden for both sides. **Fix (2026-12-08):** sweep reports already recorded the golden per scenario (`baseline_run_id`); the per-scenario console line now prints `R#<golden> V#<run>`. New `vibqa sweep --golden-from <report.json>` (sweep or compare-builds report) pins each scenario's golden when it is still an ok, current Retail run with a matching oracle fingerprint; otherwise it warns with the reason and falls back to the newest current golden. `--resume` with a pin keeps only comparisons against the pinned golden; `--golden-from` with `--refresh-retail` is rejected. The report gains `golden_from`, `golden_pinned`, `golden_pin_fallbacks`. Still open: `compare-builds` does not force the same golden on both sides of a stored comparison.
