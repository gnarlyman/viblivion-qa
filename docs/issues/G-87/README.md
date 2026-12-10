# G-87: High-FPS Physics (`bhkCharacterStateSwimming`, Audit A-3) — 4x Slower Water Surface Settle, Pitched Swim Drift & Dive Clamp

- **Status:** **STAGED (`wt_high_fps_physics` @ `f9696bb`) — Ready for PR**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-87` (Static Audit `A-3`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Character Swimming State (Tier A) |
| **Status** | **STAGED (`E:\ViblivionQA\worktrees\wt_high_fps_physics`, branch `fix/high-fps-physics-audit` @ `f9696bb`)** — Stacked on `origin/main` (`9147eb3`) + PR #92 (`868ee95`) |
| **Evidence Level** | **Direct Before -> After Runtime Quantitative Proof** (`s_water_swim_horse` & `s_phys_water_plunge_bob_arrow` across 60–240 Hz + VRR) |
| **Source Location** | `src/BSHavok/bhkCharacterStateSwimming.cpp:43, 78-92` |
| **Guarding Scenarios** | `s_water_swim_horse`, `s_phys_water_plunge_bob_arrow` |

## What the Player Sees

1. When entering water slightly above the treading-water float depth, cresting a surface bob hands-off, or swimming at the surface while looking slightly up or down (`Angle X != 0`), the player character sinks down to equilibrium **4x slower at 240 FPS**, floating ~`10 u` too high above the water surface after `1.3s` and drifting during shore-exit swimming.
2. When plunging off a high bridge or cliff into deep water, per-frame `m_maxVelocityDelta = 100.0f` brakes downward entry velocity **4x faster per second at 240 FPS**.

## Root Cause & Surgical Fix

- **Root Cause:** In `bhkCharacterStateSwimming::UpdateVelocity`, `hkCharacterMovementUtil::calculateMovement` (`m_gain = 1.0f`) followed by `if (rVelocity(2) > 0) OutVelocity(2) = 0` resets `OutVelocity(2)` on **every single frame** across all camera pitches. Line 78 then set `fFactor = C->StepInfo.m_deltaTime`, yielding a 4x slower downward settle speed `v_z = g * dt` at 240 FPS instead of the 60 Hz equilibrium step `g * (1/60s)`. Meanwhile, line 43 left `muInput.m_maxVelocityDelta = 100.0f` unscaled per frame.
- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `f9696bb`):** Use `fFactor = fRefStep` at line 78 across all camera pitches when `fswimFloatPos > fWaterHeight` and `(1/60) - dt > 1e-3f`; scale `m_maxVelocityDelta = 100.0f * (dt / fRefStep)`. *(Line 118 `0.0166f` left untouched — proven FPS-invariant False Positive in [R-13](../R-13/README.md).)*

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240`.
2. Open the console (`` ` ``) from any save or New Game and run:
   ```text
   coc ICTalosBridge03
   player.SetPos X 3616
   player.SetPos Y 63488
   player.SetPos Z -20
   ```
3. Close the console without touching movement keys for `1.5` seconds while treading water, then open the console and run `player.GetPos Z`.
4. **Broken behavior (before fix):** At 240 FPS, `player.GetPos Z` only reaches `~ -24` after `1.5s` (camera visibly sits ~`10 u` higher above the water horizon) instead of settling smoothly to `~ -34.3` as at 60 FPS (`iMaxFPS=60`).

## Verification & Visual Evidence (`build_id=96` -> `build_id=102`)

- **Surface hands-off settle (`1.33s` from `Z = -20` in Lake Rumare):** 60 Hz settled to `Z = -34.27 u`; Baseline `b96` 240 Hz stalled at `Z = -24.19 u` (**`+10.08 u` error**); Fixed `b102` 240 Hz settled to **`Z = -34.35 u` (`-0.08 u` delta)**.
- **Pitched shore-exit surface swimming (`SetAngle X -15` in `s_phys_water_plunge_bob_arrow`):** 240 Hz `GetPos: X` converged to **`3607.54` (`0.15 u` vs 60 Hz `3607.39`)**, and the full `1,557.0 u` plunge + dive + underwater shot trajectory passes all 6 rates (`60..240 Hz` + `VRR`) with `0.21–1.37 u` end drift (`< 0.09%`).

![Bug A-3 Water Surface Settle & Dive Plot](plot_water_surface_settle_dive.png)
![Bug A-3 Water Surface Settle Triptych](triptych_water_surface_settle_240hz.png)
![Bug A-3 Water Surface Settle Blink GIF](blink_water_surface_settle_240hz.gif)
