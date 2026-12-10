# G-95: High-FPS Camera/Mount (`PlayerCharacter` / `MobileObject`, Audit B-2) — Linear Euler Arm, Chase Cam & Horse Pitch Lerps

- **Status:** **STAGED (`wt_high_fps_physics` @ `3abaeb8`) — Ready for PR**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-95` (Static Audit `B-2`) |
| **Domain / Category** | Game Issue (`viblivion`) — Tier B Camera / Arm / Mount Smoothing |
| **Status** | **PREVIEW PR3 READY (`gnarlyman/viblivion`, branch `preview/pr-high-fps-traps-camera-turn` @ `1d5173b`)** |
| **Evidence Level** | **Direct 240 Hz Before -> After Chase-Camera Quantitative & Visual Proof** (`g95_pr3_*` & `s_phys_chase_cam_lerp` on isolated `main #103` vs PR3 `#110`, plus `g95_gnd_*` — quantified `~0.85 deg` / `4–10 px` screen shift during a 90° camera whip, while arm/eye/quadruped-pitch sites provide small exactness parity fixes) |
| **Source Location** | `src/Oblivion/AI/PlayerCharacter.cpp:8388-8398, 8720-8750, 10861-10868`, `src/Oblivion/AI/MobileObject.cpp:923-933` |
| **Guarding Scenarios** | `s_phys_chase_cam_lerp`, `s_phys_mounted_horse_gallop_turn_jump_slope`, `s_phys_ballistic_arrow_drop_push_cam`, `s_look_around` |

## What the Player Sees

Linear Euler smoothing `x += (target - x) * (k * dt)` (`10 * dt` 1st-person attack/block arm follow, `4 * dt` 3rd-person chase camera XY lag, `0.25 * dt` dead camera eye-height drop, and `1.0 * dt` mounted horse slope pitch) drifts slightly between discrete 60 Hz Euler steps `(1 - k/60)^(60t)` and continuous high-FPS steps `(1 - k*dt)^(t/dt)`.

## Root Cause & Fix

Converted 1st-person attack/block arm follow (`10 * dt`), 3rd-person chase camera XY lag (`4 * dt`), dead camera eye-height drop (`0.25 * dt`), and horse slope pitch (`1.0 * dt`) from linear Euler steps `x += (target - x) * (k * dt)` to exact exponential decay `1.0f - powf(1.0f - g60, dt / fRefStep)` when `0 < g60 < 1` and `fRefStep - dt > 1e-3f`, matching 60 Hz smoothing trajectories identically across all framerates.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240` in `Oblivion.ini`.
2. Enter 3rd-person (`R`), attack/block in 1st-person, move the camera, or ride a horse across steep slopes.
3. **Broken behavior (before fix):** Linear Euler damping trajectories diverge slightly from `iMaxFPS=60` discrete smoothing curves.

## Verification & Visual Evidence (`main #103` -> `PR3 #110`, plus `b96 -> b102` Matrix)

- **Honest magnitude assessment:** With `Oblivion.esm`'s `fChase3rdPersonXYMult = 4.0`, linear Euler `4 * dt` vs exponential `1 - powf(1 - 4/60, dt / (1/60))` differs by only `~0.94%` (`~0.85°` yaw / `4–10 px` screen shift during a sharp 90° whip) — a subtle follow-timing refinement rather than a game-breaking bug.
- **Measured runtime proof (`g95_pr3_*` on `main #103` vs PR3 `#110`):** During a sudden 90° Talos Bridge camera swing, `main 240 Hz` lags `-4 px` right of the 60 Hz brazier reference at `26.313s` (**`38,451 px`** shadow-free upper-half diff vs 60 Hz; `101,920 px` full-frame including lower ground-shadow toggle), whereas `PR3 240 Hz` converges cleanly to **`0 px` camera shift** (**`12,706 px`** upper-half diff vs `60 Hz` / `41,405 px` upper-half vs `#103` `240 Hz`, shrinking `+10 -> +8 -> +5 -> +4 -> +3 -> +2 -> +1 px` along the analytical decay curve).
- `s_phys_mounted_horse_gallop_turn_jump_slope` (`V#7591`/`V#7592` on PR3 `#110`), `s_phys_chase_cam_lerp` (`V#7564`/`V#7566`), and `s_look_around` (`V#7569`/`V#7570`) pass with zero regressions.
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [physics_fps_audit.md](../../reports/physics_fps_audit.md).

![Bug G-95 Chase Camera Follow Triptych](triptych_chase_camera_lag_240hz.png)
![Bug G-95 Chase Camera Follow Blink GIF](blink_chase_camera_lag_240hz.gif)
