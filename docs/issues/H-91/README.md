# ~~H-91: QA Runner & Scripts — `s_exotic_creatures_weapons` Spawned Actors Raced (and the End Walk Touched the Spider)~~

| Field | Value |
|---|---|
| **ID** | `H-91` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — `s_exotic_creatures_weapons` Spawned Actors Raced (and the End Walk Touched the Spider) |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker a7b0: Retail goldens `R#2123` and `R#2382` are byte-identical; viblivion runs differ from f3019 (`V#2892`, `V#3010`, `V#3076`). Spawned actors with AI on shove the player and each other at thread-dependent times, the hedge wizard's summon happens only in some runs, and that shifts later FormIDs and end positions (H-81 class). **Fix:** `tai` right after the first two spawns; every spawned ref pinned with `prid` / `setpos` / `setangle` at least ~75 u apart; all five creatures spawned before the Shock staff; and the closing walk cut from 30 to 12 frames (at 30, the player brushed the spider: Retail x 1747.7 vs viblivion 1774.7, `R#3310` / `V#3317`). **Scores (H-83 shim):** before `V#3271` vs `R#2123` 75.22 / 59.31 / 87.32; after `R#3318` vs `V#3325` / `V#3326` **90.54 / 83.23 / 96.92**, all 11 shots byte-identical between the two runs. What still costs points: hunger and zombie drift off their pins (this also varies between Retail goldens), the hedge wizard's robe colour (RNG order; matched under `--thread-sched` `V#3273`), and staff-hit knockback. Side finding: G-62.
