# G-87: High-FPS Physics (`bhkCharacterStateSwimming`, Audit A-3) — 4x Slower Water Surface Settle, Pitched Swim Drift & Dive Clamp

- **Status:** **RESOLVED PENDING #115 MERGE — see 2026-12-15 entry below**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-87` (Static Audit `A-3`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Character Swimming State (Tier A) |
| **Status** | **RESOLVED PENDING #115 MERGE — see 2026-12-15 entry below** |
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

Verified on unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60`) from both Level-1 New Game (even with Fortify Speed/Athletics buffs) and `weye` saves on wide-open unobstructed sandy shore north of Talos Bridge (`2+`-line blocks auto-execute on `Ctrl+V` when PR `#102` is present):

- **(a) Warp into open water in 1st-person, normalize swim stats, & swim hands-free onto the unobstructed beach:** Stay in **1st-person view (`R` if in 3rd-person)** so the camera stays clear in open water facing the sandy beach (`285°` = `4.9742` rad). Open `` ` ``, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if your save started outdoors`), paste Block 2 (`HoldKey 17`), watch shoreline/buoyancy for `~2.4 s`, then paste Block 3:
- **(b) Console commands (`Ctrl+V`):**
  ```text
  stopquest Tutorials
  stopquest MQ01
  tgm
  player.PositionWorld 3650 64600 -25 4.9742 Tamriel
  fw 00038EEE 1
  set gamehour to 12
  ```
  Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, and paste *(for pure vertical hands-off settle, use `player.SetPos X 3650 / Y 64600 / Z -20` and `Angle X 0` without `HoldKey 17` and watch the waterline drop for `1.5 s`)*:
  ```text
  player.SetAngle Z 285
  player.SetAngle X -15
  player.ForceAV Speed 40
  player.ForceAV Athletics 0
  SetGS fMoveRunMult 1.0
  SetGS fMoveRunAthleticsMult 0.0
  SetGS fMoveNoWeaponMult 1.0
  SetGS fMoveEncumEffect 0.0
  SetGS fMoveEncumEffectNoWea 0.0
  SetGS fMoveSneakMult 1.0
  HoldKey 17
  ```
  Close `` ` ``, swim hands-free toward the open beach for **`~2.4 s`**, then reopen `` ` `` and paste:
  ```text
  ReleaseKey 17
  player.GetPos X
  player.GetPos Y
  ```
  *(Note: `player.GetPos Z` clamps to `GetWaterHeight() - 5.0 = -5.00` while near the water surface via `Actor::GetLocationOnReference()`, so surface buoyancy depth is observed against the beach slope or `state.log`.)*
- **(c) Observed results:**
  - **Before (`240 FPS`):** Vertical surface settle runs 4x slower (`Z = -23.87 u` at `1.47 s` vs. `-33.09 u` Retail `60 Hz`), leaving the swimmer higher (`Z = -58..-64 u`) and drifting `~18–20 u` farther west (`3478.90, 64666.76` Level-1 / `3463.71, 64674.42` `weye`).
  - **After (`240 FPS`, matching `60 FPS`):** Settles promptly (`Z = -33.19 u` at surface; `-76..-77 u` here matching `-84 u` `60 Hz`) and converges onto `(3498.40, 64671.36)` Level-1 / `(3481.58, 64678.79)` `weye`, matching `60 Hz` (`3498.84, 64676.45`; `0.15 u` shore-exit parity in `s_phys_water_plunge_bob_arrow`).

## Verification & Visual Evidence (`Base #107` -> `PR #92 #108`, plus `b96 -> b102` Matrix)

- **Isolated PR #92 checks (`build_id=108` vs `Base #107`):**
  - `s_water_swim_horse` (`f02296`, `240 Hz`): `Base #107` (`V#7588`) diverges `59,478 px` vs Retail `R#6171` (`Z = -23.87 u` vs `-33.09 u` at `1.47s`); `PR #92 #108` (`V#7590`) settles to `Z = -33.19 u` and cuts divergence nearly in half (`31,777 px`).
  - `s_phys_water_plunge_bob_arrow` (`f03945`, `240 Hz`): `Base #107` (`V#7567`) drifts to `GetPos: X = 3609.09` (`17,742 px` vs Retail `R#6516`); `PR #92 #108` (`V#7572`) converges to `GetPos: X = 3607.54` (`2,555 px` vs Retail).

- **Surface hands-off settle (`1.33s` from `Z = -20` in Lake Rumare):** 60 Hz settled to `Z = -34.27 u`; Baseline `b96` 240 Hz stalled at `Z = -24.19 u` (**`+10.08 u` error**); Fixed `b102` 240 Hz settled to **`Z = -34.35 u` (`-0.08 u` delta)**.
- **Pitched shore-exit surface swimming (`SetAngle X -15` in `s_phys_water_plunge_bob_arrow`):** 240 Hz `GetPos: X` converged to **`3607.54` (`0.15 u` vs 60 Hz `3607.39`)**, and the full `1,557.0 u` plunge + dive + underwater shot trajectory passes all 6 rates (`60..240 Hz` + `VRR`) with `0.21–1.37 u` end drift (`< 0.09%`).

![Bug G-87 Water Surface Settle & Dive Plot](plot_water_surface_settle_dive.png)
![Bug G-87 Water Surface Settle Triptych](triptych_water_surface_settle_240hz.png)
![Bug G-87 Water Surface Settle Blink GIF](blink_water_surface_settle_240hz.gif)

## 2026-12-15: tested against new-coke/viblivion#115

- `#92` and `#99`, which carried the earlier fix, were closed without merge on 2026-12-15. [#115](https://github.com/new-coke/viblivion/pull/115) (fixed-60 Hz simulation) replaces them.
- Builds: `163` = `main` `04cedf5` + `#115` `f896df4`; control `164` = `main` `04cedf5`. `s_repro_idle_long`, `--shim` at the script's FPS.
- **Result:** **FIXED BY [#115](https://github.com/new-coke/viblivion/pull/115) `f896df4`** — 240 FPS `3518.40, -77.98` = 60 FPS (`main` 240 `3496.66, -61.98`). Reopens if #115 is not merged.
- **Runs:** [`8_g87.txt`](../../repro/pr92/8_g87.txt): main V#9623 FAIL / 60 V#9671; #115 V#9624 PASS / 60 V#9672
- **Second runs:** Repeats, identical: #115 V#9728, main V#9729. No verdict changed.
- **Re-verify on merge:** rerun on the merged `main` when `#115` merges or its head changes.
