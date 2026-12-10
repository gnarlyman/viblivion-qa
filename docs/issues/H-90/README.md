# H-90: Retail Makes No End Save When the Script Ends With the Console Open (Sometimes)

| Field | Value |
|---|---|
| **ID** | `H-90` |
| **Domain** | Harness / Retail Oracle |
| **Category / Title** | Retail Makes No End Save When the Script Ends With the Console Open (Sometimes) |
| **Status** | **OPEN — trigger not understood** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker a022: `s_creature_brawl` drafts that ended with the console open got 0 Retail saves (`R#3237`, `R#3243`, `R#3251`, `R#3255`, `R#3263`, `R#3264`); closing the console fixed it (`R#3278`, `R#3291`). The old script also ended with the console open yet saved (`R#2132`), so the trigger is unclear. Scenario authors should close the console before the end.
