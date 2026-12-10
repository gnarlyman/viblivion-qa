# ~~H-106: `s_wave2_magic_vampire_shrine` Depended on Creature and NPC AI~~

| Field | Value |
|---|---|
| **ID** | `H-106` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_wave2_magic_vampire_shrine` Depended on Creature and NPC AI |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

In the WarehouseCreatures section (last 8 shots, SSIM 0.24–0.41), skeletons, the creature and guards fought and wandered. Four viblivion runs (`V#2964` / `2974` / `2988` / `3060`) differed from each other by as much as from Retail (vib-vs-vib SSIM 0.23–0.96). Chapel and Weye NPCs also wander (the priest in `f09271`). **Fix:** `tai` (all AI off) before `coc WeyeExterior`; `V#3433`'s Harness.log shows `All AI Processing is  Off`. Each of five spawns is selected by a console click at screen centre, because spawn IDs vary run to run (0x900–0x903), then pinned with `SetPos` 1772 / 2066 / 7007 and `SetAngle Z 0`; the previous spawn is disabled before the next is placed. The guard clicks wait about 180 frames after `placeatme`; an earlier click hit the door behind the guard, probably because the guard's model had not loaded (inferred). After the gate moveto, the player is pinned (`SetPos` 1665 / 2494 / 7062), because with AI off the engines land in different spots (Retail (1653, 2494), viblivion (1665, 2477)). Two console-check shots were added; `exit_frame` is 17813. Trade-off: creatures and guards no longer fight, flee or follow. **Validated (build 53):** 73.3 → 86.97 / 86.97 (`R#3442` vs `V#3452` / `V#3453`, 22 shots identical between the two viblivion runs). **Still open:** `f05327 after_vampire_feed` (SSIM 0.35; the camera after feeding differs, the same on every viblivion run, cause unknown); save hard gate QUST `0x00024299` payload mismatch (not investigated).
