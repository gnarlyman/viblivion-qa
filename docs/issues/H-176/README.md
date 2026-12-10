# H-176: No CLI Command to Re-Score Existing Runs After an Exemptions Edit

| Field | Value |
|---|---|
| **ID** | `H-176` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | No CLI Command to Re-Score Existing Runs After an Exemptions Edit |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

After `scenarios/exemptions.json` changes, existing comparisons keep their old scores until rerun. The H-160 fix had to call `get_cached_or_compare_runs(force_recompute=True, persist_observations=True)` directly. Add `vibqa rescore --scenario <s> [--build-id N]` (or a sweep `--rescore-only`).
