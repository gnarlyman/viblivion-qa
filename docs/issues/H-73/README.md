# ~~H-73: Retail Oracle / QA Runner — Boot Weather Pin Types into a Console the Script Opened (`s_death_load`; H-23 layer 2)~~

| Field | Value |
|---|---|
| **ID** | `H-73` |
| **Domain** | Harness / QA |
| **Category / Title** | Retail Oracle / QA Runner — Boot Weather Pin Types into a Console the Script Opened (`s_death_load`; H-23 layer 2) |
| **Status** | ~~**FIXED in `71181d3`**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w15: `s_death_load` opens its console at 770; the `world_entry` pin started at 775 (`weather_sync.py`), so its backquote closed the script's console and `set gamehour to 12` was typed into gameplay, where `t` opened Wait. Both engines sat behind "You cannot wait while trespassing." from the first shot (f1192) to the last (f3128): the wolf, quicksave, death and load never ran (`R#2141`, `R#2377`, `V#2910`; the old golden `R#387` showed the intended sequence). Its 95.31 score was fake. Fix: when the script's console is open at the pin's start, the pin runs at the script's console-open frame and the script shifts after it; only `s_death_load` is affected, and it now records the pin rule so its old goldens are stale. New golden pending. **Validated:** new golden + `V#` on build 53 scored 80.56 (honest: the wolf/quicksave/death/load sequence now runs).
