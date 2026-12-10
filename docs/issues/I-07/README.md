# ~~I-07: Console Click-Select Picked an Object Far From the Cursor (`InterfaceManager::Idle` `BOUND_INTERSECT`)~~

| Field | Value |
|---|---|
| **ID** | `I-07` |
| **Domain** | **Game Issue (`viblivion` — Vanilla Byte-Match / UI Picking)** |
| **Category / Title** | Console Click-Select Picked an Object Far From the Cursor (`InterfaceManager::Idle` `BOUND_INTERSECT`) |
| **Status** | ~~**MERGED ON `main` (PR #76 (`117b555`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`InterfaceManager.cpp` had a spurious `activatePick.SetIntersectType((NiPick::IntersectType)0)` (`BOUND_INTERSECT`) not present in vanilla 1.2.0416 (`0x005821F0`), skipping triangle intersection and distance sorting in `NiPick::PickObjects`. Reproduced via `s_console_click_disable_barrel` (`R#2757` vs `V#2758`, `78.52%` head: clicked through barrel `000472BA` and disabled building `0003847F`). Verified fixed on build `#43` (`R#2757` vs `V#2767`, `91.30%` head, `93.29%` visual: selects `"Barrel" (000472ba)`, removes barrel, `GetDisabled >> 1`).

## Evidence & References

`new-coke/viblivion#76`; `s_console_click_disable_barrel` (`b68193b`); `R#2757`/`V#2758` -> `V#2767`

## Co-Located Visual Assets

![I-07 — pr76_after_disable.png](pr76_after_disable.png)
![I-07 — pr76_console_click_select.png](pr76_console_click_select.png)
