# G-87: High-FPS Physics (`bhkCharacterStateSwimming`, Audit A-3) — 4x Slower Water Surface Settle, Pitched Swim Drift & Dive Clamp

- **Status:** **OPEN UPSTREAM ([`new-coke/viblivion#92`](https://github.com/new-coke/viblivion/pull/92), branch `fix/havok-fps-unlock-gates` @ `8adf67d`, folded from `gnarlyman/viblivion#3`)**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-87` (Static Audit `A-3`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Character Swimming State (Tier A) |
| **Status** | **OPEN UPSTREAM ([`new-coke/viblivion#92`](https://github.com/new-coke/viblivion/pull/92), branch `fix/havok-fps-unlock-gates` @ `8adf67d`, folded from `gnarlyman/viblivion#3`)** |
| **Evidence Level** | **Direct 240 Hz Before -> After Runtime Quantitative & Visual Proof** (`s_water_swim_horse` `#107` `V#7588` -> `#108` `V#7590` `f02296` Retail diff `59,478 -> 31,777 px`; `s_phys_water_plunge_bob_arrow` `#107` `V#7567` -> `#108` `V#7572` `f03945` Retail diff `17,742 -> 2,555 px`, `X: 3609.09 -> 3607.54`; plus `60–240 Hz + VRR` matrix) |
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
3. Close the console without touching movement keys for `1.5` seconds while treading water and watch the shoreline horizon drop against the bridge arch/rocks. *(Note: `player.GetPos Z` clamps to `GetWaterHeight() - 5.0 = -5.00` while near the water surface via `Actor::GetLocationOnReference()`, so surface buoyancy depth is observed visually against the shoreline rather than via `player.GetPos Z`; alternatively, run `player.SetPos X 3620`, `Y 63488`, `Z -25`, `Angle Z 270`, `Angle X -15`, close console, and swim forward `W` for `~2.1s` up onto the dry shore bank before checking `player.GetPos X`: `3609.09` Before vs `3607.54` After, matching 60 Hz `3607.39`.)*
4. **Broken behavior (before fix):** At 240 FPS, surface settle runs 4x slower (`Data.Location.z` only reaches `-23.87 u` at `1.47s` vs `-33.09 u` Retail `60 Hz`), leaving the first-person camera visibly sitting ~`9–10 u` higher above the shoreline horizon than at `iMaxFPS=60`.

## Verification & Visual Evidence (`Base #107` -> `PR #92 #108`, plus `b96 -> b102` Matrix)

- **Isolated PR #92 checks (`build_id=108` vs `Base #107`):**
  - `s_water_swim_horse` (`f02296`, `240 Hz`): `Base #107` (`V#7588`) diverges `59,478 px` vs Retail `R#6171` (`Z = -23.87 u` vs `-33.09 u` at `1.47s`); `PR #92 #108` (`V#7590`) settles to `Z = -33.19 u` and cuts divergence nearly in half (`31,777 px`).
  - `s_phys_water_plunge_bob_arrow` (`f03945`, `240 Hz`): `Base #107` (`V#7567`) drifts to `GetPos: X = 3609.09` (`17,742 px` vs Retail `R#6516`); `PR #92 #108` (`V#7572`) converges to `GetPos: X = 3607.54` (`2,555 px` vs Retail).

- **Surface hands-off settle (`1.33s` from `Z = -20` in Lake Rumare):** 60 Hz settled to `Z = -34.27 u`; Baseline `b96` 240 Hz stalled at `Z = -24.19 u` (**`+10.08 u` error**); Fixed `b102` 240 Hz settled to **`Z = -34.35 u` (`-0.08 u` delta)**.
- **Pitched shore-exit surface swimming (`SetAngle X -15` in `s_phys_water_plunge_bob_arrow`):** 240 Hz `GetPos: X` converged to **`3607.54` (`0.15 u` vs 60 Hz `3607.39`)**, and the full `1,557.0 u` plunge + dive + underwater shot trajectory passes all 6 rates (`60..240 Hz` + `VRR`) with `0.21–1.37 u` end drift (`< 0.09%`).

![Bug G-87 Water Surface Settle & Dive Plot](plot_water_surface_settle_dive.png)
![Bug G-87 Water Surface Settle Triptych](triptych_water_surface_settle_240hz.png)
![Bug G-87 Water Surface Settle Blink GIF](blink_water_surface_settle_240hz.gif)
