# H-181: `s_wave2_magic_vampire_shrine` Never Actually Sleeps in the Unowned Bed

| Field | Value |
|---|---|
| **ID** | `H-181` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_wave2_magic_vampire_shrine` Never Actually Sleeps in the Unowned Bed |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`prid 0003db98` + `Activate player 1` opens no sleep menu on either engine (the `unowned_bed_sleep_menu` shot shows only a wall), so the clicks at 5475/5667 land in gameplay as fist attacks and the "sleeps in unowned bed" intent is never tested. Fix: find a working way to open the sleep menu (click the bed with the crosshair on it, or move the player to face it and press the activate key), then add the wait-menu inputs.
