# G-94: High-FPS Gameplay (`PlayerCharacter`, Audit B-1) — 3rd-Person Turn-In-Place Animation Scale 4x Too Small

- **Status:** **STAGED (`wt_high_fps_physics` @ `3abaeb8`) — Ready for PR**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-94` (Static Audit `B-1`) |
| **Domain / Category** | Game Issue (`viblivion`) — Tier B Gameplay / Turn-In-Place Animation |
| **Status** | **STAGED (`E:\ViblivionQA\worktrees\wt_high_fps_physics`, branch `fix/high-fps-physics-audit` @ `3abaeb8`)** — Stacked on `origin/main` (`9147eb3`) + PR #92 (`868ee95`) |
| **Evidence Level** | **240 Hz Matrix Executed (`b102`) Without Isolated `shim_state.jsonl` Animation-Phase Probe Delta** (`s_look_around` & `s_phys_ballistic_arrow_drop_push_cam` pass 60–240 Hz + VRR; algebraic proof) |
| **Source Location** | `src/Oblivion/AI/PlayerCharacter.cpp:5165` |
| **Guarding Scenarios** | `s_look_around`, `s_phys_ballistic_arrow_drop_push_cam` |

## What the Player Sees

In 3rd-person view, turning in place with the mouse or right thumbstick triggers sluggish or barely-visible footwork animations at high framerates (**4x smaller turn-scale input at 240 FPS** than at 60 FPS).

## Root Cause & Fix

`fPCTurnScale = fabs(turn) / (fMouseSensitivity * 24.0)` divided per-frame yaw delta `turn` by a 60 Hz per-frame constant (`24.0`) without scaling by `(1/60) / afDelta`, making 3rd-person turn-in-place footwork animations **4x too slow/small at 240 FPS**. Normalized `turn` by `fRefStep / afDelta` when `afDelta > 0.0f && fRefStep - afDelta > 1e-3f` before clamping `<= 1.5f`.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240` in `Oblivion.ini`.
2. Load any save or start a New Game, press `R` to enter 3rd-person view while standing still, and rotate the camera smoothly with the mouse or right stick.
3. **Broken behavior (before fix):** 3rd-person turn-in-place footwork animation scales 4x smaller at 240 FPS than at `iMaxFPS=60`.

## Verification (`build_id=96` -> `build_id=102`)

- Algebraic normalization verified (`fRefStep / afDelta`); `s_look_around` & `s_phys_ballistic_arrow_drop_push_cam` pass across all 6 rates (`60/90/120/144/240 Hz` + `VRR`) under both `bPhysicsInterpolation=1` & `0`, plus `0` regressions across the 73-scenario 60 Hz sweep.
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [physics_fps_audit.md](../../reports/physics_fps_audit.md).
