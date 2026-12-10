# G-95: High-FPS Camera/Mount (`PlayerCharacter` / `MobileObject`, Audit B-2) — Linear Euler Arm, Chase Cam & Horse Pitch Lerps

- **Status:** **STAGED (`wt_high_fps_physics` @ `3abaeb8`) — Ready for PR**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-95` (Static Audit `B-2`) |
| **Domain / Category** | Game Issue (`viblivion`) — Tier B Camera / Arm / Mount Smoothing |
| **Status** | **STAGED (`E:\ViblivionQA\worktrees\wt_high_fps_physics`, branch `fix/high-fps-physics-audit` @ `3abaeb8`)** — Stacked on `origin/main` (`9147eb3`) + PR #92 (`868ee95`) |
| **Evidence Level** | **240 Hz Matrix Executed (`b102`) Without Isolated `shim_state.jsonl` Camera-Lag Probe Delta** (matrix scenarios pass across 60–240 Hz + VRR; algebraic exponential conversion proof) |
| **Source Location** | `src/Oblivion/AI/PlayerCharacter.cpp:8383, 8704, 8712, 10824`, `src/Oblivion/AI/MobileObject.cpp:923` |
| **Guarding Scenarios** | `s_phys_mounted_horse_gallop_turn_jump_slope`, `s_phys_ballistic_arrow_drop_push_cam`, `s_look_around` |

## What the Player Sees

Linear Euler smoothing `x += (target - x) * (k * dt)` (`10 * dt` 1st-person attack/block arm follow, `4 * dt` 3rd-person chase camera XY lag, `0.25 * dt` dead camera eye-height drop, and `1.0 * dt` mounted horse slope pitch) drifts slightly between discrete 60 Hz Euler steps `(1 - k/60)^(60t)` and continuous high-FPS steps `(1 - k*dt)^(t/dt)`.

## Root Cause & Fix

Converted 1st-person attack/block arm follow (`10 * dt`), 3rd-person chase camera XY lag (`4 * dt`), dead camera eye-height drop (`0.25 * dt`), and horse slope pitch (`1.0 * dt`) from linear Euler steps `x += (target - x) * (k * dt)` to exact exponential decay `1.0f - powf(1.0f - g60, dt / fRefStep)` when `0 < g60 < 1` and `fRefStep - dt > 1e-3f`, matching 60 Hz smoothing trajectories identically across all framerates.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240` in `Oblivion.ini`.
2. Enter 3rd-person (`R`), attack/block in 1st-person, move the camera, or ride a horse across steep slopes.
3. **Broken behavior (before fix):** Linear Euler damping trajectories diverge slightly from `iMaxFPS=60` discrete smoothing curves.

## Verification (`build_id=96` -> `build_id=102`)

- Algebraic exponential equivalence verified; `s_phys_mounted_horse_gallop_turn_jump_slope`, `s_phys_ballistic_arrow_drop_push_cam`, and `s_look_around` pass across all 6 rates (`60/90/120/144/240 Hz` + `VRR`) under both `bPhysicsInterpolation=1` & `0`, plus `0` regressions across the 73-scenario 60 Hz sweep.
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [physics_fps_audit.md](../../reports/physics_fps_audit.md).
