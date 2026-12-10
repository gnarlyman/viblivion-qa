# ~~H-66: QA Runner & Scripts — Cursor-Homing `mouse_move -400 400` Lands in Gameplay and Turns the Camera 137.5° (`s_guard_arrest_jail`)~~

| Field | Value |
|---|---|
| **ID** | `H-66` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — Cursor-Homing `mouse_move -400 400` Lands in Gameplay and Turns the Camera 137.5° (`s_guard_arrest_jail`) |
| **Status** | ~~**FIXED in `a6fa216`**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w14: the script homes the cursor with `mouse_move -400 400` at script frames 2020–2026 for the tutorial popup, but the popup is not up yet, so the moves turn the camera in gameplay. Retail turns at unpaused keys 380–386, viblivion at 417–424 (`V#2698` b37, `V#2922` b53): the 37-key gap is the H-56 jail-load offset, which the edge rule cannot absorb, so the 137.5° yaw failure costs 25% of the state track (~8.75 headline pp) and changes the floor angle in shots `f2253`–`f2413` (sheet `workers\w14\gaj3.png`). **Fix:** home the cursor only after the popup is up (after ~frame 2090), or dismiss it by key. Also (w14): the build 37 → 53 jump (54.2/61.7 → 78.0, same golden `R#2152`) is mostly the comparator (`999888a`: recomputed `V#2698` track 40 → 75); ~+4 pp of visual at `f1483`–`f1833` (dialogue camera frames the tapestry as on Retail instead of a stone wall) is build 53, likely PR #74 (one run; unproven); `V#2716` is the H-50/H-56 outlier. **Corrected cause and fix (`a6fa216`):** the box is the vanilla Tutorials jail popup (MQ01 140, H-62), which opens after the homing and Continue click on both engines and stays to the end (`R#2152`/`V#2922` f2253–f2413). Set `Tutorials.JailHelp` to 2 early (+67 frames from 919) and dropped the homing/click. Validated: `R#2954` vs `V#2963` 86.81 (was 78.0). **Second pass:** 91.94 (state 99.89).
