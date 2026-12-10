# H-151: An 8-Frame Menu-Open Shift Costs −7 Headline in `s_wave4_prison_crime_stats_menus`

| Field | Value |
|---|---|
| **ID** | `H-151` |
| **Domain** | Harness / QA Comparator (state alignment) |
| **Category / Title** | An 8-Frame Menu-Open Shift Costs −7 Headline in `s_wave4_prison_crime_stats_menus` |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

No shot dropped; the state track fell 100 → 39.87 (8 cell mismatches, 2884 u position gap). The menu after the phase-4 attacks opens at Retail f5591 on the new goldens (R5522, R5524, identical) vs f5599 on the old one (R3329); viblivion opens it at script frame 4631 (old timing) in about 29 of 36 recent runs and at 4623 (new timing) in 7 (V5737 scores 98.1 against the new golden). After the cell anchor (offset −7), viblivion's last pre-menu samples (cand 4799–4805) are still paired with Retail samples after the teleport, so cell and position score 0. Fix: also anchor at mode transitions, or skip pairs that cross a menu boundary. The underlying 8-frame variance is viblivion-side and unexplained.
