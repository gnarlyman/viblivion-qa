# G-99: Grass Still Looks Different on Retail Compared to viblivion After PR #82

| Field | Value |
|---|---|
| **ID** | `G-99` |
| **Domain** | Game Issue / Rendering / Terrain Grass |
| **Category / Title** | Grass Still Looks Different on Retail Compared to viblivion After PR #82 |
| **Status** | **OPEN — recurring after PR #82 (`G-73` / `G-39`); needs triage** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

User-reported 2026-12-10: grass still looks noticeably different on Retail compared to viblivion even after [PR #82](https://github.com/new-coke/viblivion/pull/82) (`8a476f2`, `G-73` / `G-39` block-corner offset fix in `TESTerrainLODManager::UpdateGrassForCell`). Separate from `H-158` RNG/thread-order placement noise; needs a fresh Retail vs viblivion visual comparison and root-cause isolation.

## Evidence & References

[PR #82](https://github.com/new-coke/viblivion/pull/82), `H-158`
