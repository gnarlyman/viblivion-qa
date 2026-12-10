# G-94: High-FPS Gameplay (`PlayerCharacter`, Audit B-1) — 3rd-Person Turn-In-Place Animation Scale 4x Too Small

- **Status:** **STAGED (`wt_high_fps_physics` @ `3abaeb8`) — Ready for PR**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-94` (Static Audit `B-1`) |
| **Domain / Category** | Game Issue (`viblivion`) — Tier B Gameplay / Turn-In-Place Animation |
| **Status** | **PREVIEW PR3 READY (`gnarlyman/viblivion`, branch `preview/pr-high-fps-traps-camera-turn` @ `1d5173b`)** |
| **Evidence Level** | **Direct 240 Hz Before -> After Runtime Quantitative & Visual Proof** (`g94_pr3_*` continuous mouse turn at 60 Hz `dx=16` vs 240 Hz `dx=4` on isolated `main #103` vs PR3 `#110` -> `6,121 px` torso/leg crop stride restoration at `25.933s`; plus `s_look_around` & `s_phys_ballistic_arrow_drop_push_cam` 6-rate parity) |
| **Source Location** | `src/Oblivion/AI/PlayerCharacter.cpp:5167-5170` |
| **Guarding Scenarios** | `s_look_around`, `s_phys_ballistic_arrow_drop_push_cam` |

## What the Player Sees

In 3rd-person view, turning in place with the mouse or right thumbstick triggers sluggish or barely-visible footwork animations at high framerates (**4x smaller turn-scale input at 240 FPS** than at 60 FPS).

## Root Cause & Fix

`fPCTurnScale = fabs(turn) / (fMouseSensitivity * 24.0)` divided per-frame yaw delta `turn` by a 60 Hz per-frame constant (`24.0`) without scaling by `(1/60) / afDelta`, making 3rd-person turn-in-place footwork animations **4x too slow/small at 240 FPS**. Normalized `turn` by `fRefStep / afDelta` when `afDelta > 0.0f && fRefStep - afDelta > 1e-3f` before clamping `<= 1.5f`.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240` in `Oblivion.ini`.
2. Load any save or start a New Game, press `R` to enter 3rd-person view while standing still, and rotate the camera smoothly with the mouse or right stick.
3. **Broken behavior (before fix):** 3rd-person turn-in-place footwork animation scales 4x smaller at 240 FPS than at `iMaxFPS=60`.

## Verification & Visual Evidence (`main #103` -> `PR3 #110`, plus `b96 -> b102` Matrix)

- Isolated 3rd-person continuous `960 px/s` horizontal mouse sweep (`g94_pr3_*` at `25.933s`, identical ground shadow across all three captures): `60 Hz` (`dx=16 px/frame`, `#103`) drives a wide turning footwork stride, `main 240 Hz` (`dx=4 px/frame`, `#103` BEFORE) keeps the character's legs narrowly planted, and `PR3 240 Hz` (`#110` AFTER) restores the wide turning footwork stride (**`6,121 px`** character-crop diff `>15` vs `#103` `240 Hz`).
- `s_look_around` (`V#7569`/`V#7570` on PR3 `#110` and 6-rate `b102` matrix) passes cleanly across `60/90/120/144/240 Hz` + `VRR` with zero regressions across the 73-scenario 60 Hz sweep.
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [physics_fps_audit.md](../../reports/physics_fps_audit.md).

![Bug G-94 3rd-Person Turn-In-Place Footwork Triptych](triptych_3p_turn_in_place_240hz.png)
![Bug G-94 3rd-Person Turn-In-Place Footwork Blink GIF](blink_3p_turn_in_place_240hz.gif)
