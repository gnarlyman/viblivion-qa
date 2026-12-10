# H-102: Non-Load Menus Close One Frame Later on viblivion

| Field | Value |
|---|---|
| **ID** | `H-102` |
| **Domain** | Harness / QA (candidate) |
| **Category / Title** | Non-Load Menus Close One Frame Later on viblivion |
| **Status** | **OPEN — worker-reported (a826)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

In `s_wave4_prison_crime_stats_menus`, three non-load menus stay open 275 / 137 / 435 frames on Retail vs 276 / 138 / 436 on viblivion. That is the remaining +1 step in the segment offsets after the H-98 fix. Check whether the menu-close input is consumed a frame later on viblivion, or whether it is the same `state.log` previous-frame convention (H-74) applied to menu-mode rows.
