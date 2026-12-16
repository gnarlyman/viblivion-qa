# G-92: High-FPS Physics (`bhkWindListener` / `hkMouseSpringAction`, Audit A-8) — Quadratic Wind Gusts & Stiff Grab Spring

- **Status:** **RESOLVED PENDING #115 MERGE — see 2026-12-15 entry below**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-92` (Static Audit `A-8`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Wind Listener & Havok MouseSpring (Tier A) |
| **Status** | **RESOLVED PENDING #115 MERGE — see 2026-12-15 entry below** |
| **Evidence Level** | **Direct 240 Hz Before -> After Runtime Quantitative & Visual Proof (`hkMouseSpringAction` Z-Grab)** + static algebraic proof for `bhkWindListener` hitch catch-ups |
| **Source Location** | `src/BSHavok/bhkWindListener.cpp:38-45`, `src/Havok/sdk/include/physics/hkutilities/mousespring/hkMouseSpringAction.cpp:121-168` |
| **Guarding Scenarios** | `s_phys_zgrab_spring_stiffness`, `s_havok_alchemy_traps`, `s_wave4_traps_hinges_oblivion_shaders` |

## What the Player Sees

1. Under `bPhysicsInterpolation=1`, whenever a frame hitch triggers `N >= 2` Havok catch-up substeps (`afTime = N/60s`), `bhkWindListener` multiplied wind force by `N + 1` *on top of* `applyForce(afTime, ...)`, causing a sudden quadratic `N*(N+1)` wind spike on hanging signs and ragdolls.
2. Under `bPhysicsInterpolation=0` above 120 FPS (`dt = 1/120s`), Z-key object grabbing and Telekinesis (`hkMouseSpringAction`) applied unscaled per-step `m_objectDamping`, `m_springElasticity * invDt`, and `m_springDamping`, making grabbed clutter noticeably stiffer and over-damped compared to 60 Hz.

## Root Cause & Surgical Fix

- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `bbf74f5`):**
  1. Under `bhkWorld::bFixedStepInterp`, keep `fscale = 1.0f` because `afTime = isteps * fMaxStepTime` already accounts for catch-up duration.
  2. In `hkMouseSpringAction::applyAction`, when `fRefStep - stepInfo.m_deltaTime > 1e-3f`, scale `m_objectDamping` via `powf(m_objectDamping, dt / fRefStep)`, `m_springElasticity` by `(dt / fRefStep)^2`, and `m_springDamping` via `1 - powf(1 - m_springDamping, dt / fRefStep)`.

## Standalone `Oblivion64.exe` Reproduction Steps

Verified on unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60`, and `[HAVOK] bPhysicsInterpolation=0` in `Oblivion.ini`) from both Level-1 New Game and `weye` saves (`2+`-line blocks auto-execute on `Ctrl+V` when PR `#102` is present):

- **(a) Warp onto dry sunlit Talos Bridge, drop Iron Cuirass (`0001C6D1`), & lift via `Z`-grab:** Ensure `bPhysicsInterpolation=0` under `[HAVOK]`. Open `` ` ``, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if your save started outdoors`), then paste Block 2 (`spawns Iron Cuirass right under the crosshair & aims down`), close `` ` ``, hold `Z` (`Grab`) and pitch/flick upward for `~2–3 s`:
- **(b) Console commands (`Ctrl+V`) & action:**
  ```text
  stopquest Tutorials
  stopquest MQ01
  tai
  tgm
  player.PositionWorld 6200 63424 1024 4.7124 Tamriel
  fw 00038EEE 1
  set gamehour to 12
  ```
  Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, paste, and close `` ` ``:
  ```text
  player.placeatme 0001C6D1 1 75 0
  player.SetAngle X 55
  ```
  Wait `~0.5 s` for the Iron Cuirass to settle at your feet, hold **`Z` (Grab)** dead-center on it, pitch smoothly upward (`~2–3 s`), then release `Z`.
- **(c) Observed results:**
  - **Before (`240 FPS, bPhysicsInterpolation=0`):** Iron Cuirass sags visibly lower while being lifted/swung (`s_phys_zgrab_spring_stiffness` `V#7539` `5,372 px` vs. `R#7523`, `5,317 px` vs. `60 Hz`) and damps stiffly.
  - **After (`240 FPS, bPhysicsInterpolation=0`):** Lifts smoothly at exact `60 Hz` / `bPhysicsInterpolation=1` height (`0 px` diff vs. `bPhysicsInterpolation=1` `V#7541`). *(Note: `bhkWindListener`'s `fscale = 1.0f` hitch-gust fix remains algebraically verified without a visual runtime diff.)*

## Verification & Visual Evidence (`main #103` -> `PR #99 #109`)

- `s_phys_zgrab_spring_stiffness` (`f02990`, holding `Z` on Iron Cuirass `0001C6D1` and pitching upward):
  - **main 240 Hz `bPhysicsInterpolation=0` (`#103` `V#7539`, BEFORE):** Iron Cuirass sags markedly lower (**`5,372 px`** diff vs Retail `R#7523`, **`5,317 px`** vs 60 Hz `V#7537`).
  - **PR #99 240 Hz `bPhysicsInterpolation=0` (`#109` `V#7545`, AFTER):** Iron Cuirass lifts back up to Retail/60 Hz equilibrium (**`2,653 px`** vs Retail, **`5,116 px`** diff vs BEFORE, and **`0 px`** difference vs `bPhysicsInterpolation=1` `V#7541`).
- `s_havok_alchemy_traps` passes cleanly on PR #99 `#109` (`V#7546` 60 Hz / `V#7548` 240 Hz).
- **`bhkWindListener` hitch-gust check (`WeyeExterior`, `signwawnetinn.nif` with NIF `iFlags = 1` = `bhkRigidBody::WIND`):** Under `[HAVOK] bPhysicsInterpolation=1` and `fMaxTime=0.1000` at `iMaxFPS=12` (`5` Havok substeps/frame) during thunderstorm weather (`fw 00038EF2 1`), `main #103` vs `PR #99 #109` differed by only `110–158 px` on the hanging Wawnet Inn sign crop over 4 s (rain streaks/foliage noise), showing no observable quadratic wind blow-out in vanilla gameplay; the `fscale = 1.0f` fix rests on algebraic protection under `bFixedStepInterp` rather than a runtime visual delta.

![Bug G-92 Z-Grab Spring Stiffness Triptych](triptych_zgrab_spring_240hz.png)
![Bug G-92 Z-Grab Spring Stiffness Blink GIF](blink_zgrab_spring_240hz.gif)

## 2026-12-15: tested against new-coke/viblivion#115

- `#92` and `#99`, which carried the earlier fix, were closed without merge on 2026-12-15. [#115](https://github.com/new-coke/viblivion/pull/115) (fixed-60 Hz simulation) replaces them.
- Builds: `163` = `main` `04cedf5` + `#115` `f896df4`; control `164` = `main` `04cedf5`. `s_repro_idle_long`, `--shim` at the script's FPS.
- **Result:** **FIXED BY [#115](https://github.com/new-coke/viblivion/pull/115) `f896df4`** — grab height `82.04` at 240 FPS (interp off) = 60 FPS (`main` 240 `66.45`). Reopens if #115 is not merged.
- **Runs:** [`2_g92.txt`](../../repro/pr99/2_g92.txt): main V#9631 FAIL / 60 V#9651; #115 V#9632 PASS / 60 V#9654. Wind part not scripted.
- **Second runs:** Repeats, identical: #115 V#9732, main V#9733. No verdict changed.
- **Re-verify on merge:** rerun on the merged `main` when `#115` merges or its head changes.
