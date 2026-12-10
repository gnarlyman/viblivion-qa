# G-92: High-FPS Physics (`bhkWindListener` / `hkMouseSpringAction`, Audit A-8) — Quadratic Wind Gusts & Stiff Grab Spring

- **Status:** **OPEN UPSTREAM (Draft — [`new-coke/viblivion#99`](https://github.com/new-coke/viblivion/pull/99), branch `fix/high-fps-havok-ragdoll-spring` @ `1f824bb`, promoted from `gnarlyman/viblivion#4`)**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-92` (Static Audit `A-8`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Wind Listener & Havok MouseSpring (Tier A) |
| **Status** | **OPEN UPSTREAM (Draft — [`new-coke/viblivion#99`](https://github.com/new-coke/viblivion/pull/99), branch `fix/high-fps-havok-ragdoll-spring` @ `1f824bb`, promoted from `gnarlyman/viblivion#4`)** |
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

1. Launch `Oblivion64.exe` with `iPresentInterval=0`, `iMaxFPS=240`, and `[HAVOK] bPhysicsInterpolation=0`.
2. `coc Weye`, look at a spawned Iron Cuirass (`player.placeatme 0001C6D1 1 55 0`) or tabletop clutter, hold `Z` (Grab) and flick the mouse upward or left/right.
3. **Broken behavior (before fix):** Under `bPhysicsInterpolation=0` at 240 FPS, grabbed items droop lower under the upward lift spring and snap stiffly with heavy damping compared to `iMaxFPS=60` or `bPhysicsInterpolation=1`.

## Verification & Visual Evidence (`main #103` -> `PR #99 #109`)

- `s_phys_zgrab_spring_stiffness` (`f02990`, holding `Z` on Iron Cuirass `0001C6D1` and pitching upward):
  - **main 240 Hz `bPhysicsInterpolation=0` (`#103` `V#7539`, BEFORE):** Iron Cuirass sags markedly lower (**`5,372 px`** diff vs Retail `R#7523`, **`5,317 px`** vs 60 Hz `V#7537`).
  - **PR #99 240 Hz `bPhysicsInterpolation=0` (`#109` `V#7545`, AFTER):** Iron Cuirass lifts back up to Retail/60 Hz equilibrium (**`2,653 px`** vs Retail, **`5,116 px`** diff vs BEFORE, and **`0 px`** difference vs `bPhysicsInterpolation=1` `V#7541`).
- `s_havok_alchemy_traps` passes cleanly on PR #99 `#109` (`V#7546` 60 Hz / `V#7548` 240 Hz).
- **`bhkWindListener` hitch-gust check (`WeyeExterior`, `signwawnetinn.nif` with NIF `iFlags = 1` = `bhkRigidBody::WIND`):** Under `[HAVOK] bPhysicsInterpolation=1` and `fMaxTime=0.1000` at `iMaxFPS=12` (`5` Havok substeps/frame) during thunderstorm weather (`fw 00038EF2 1`), `main #103` vs `PR #99 #109` differed by only `110–158 px` on the hanging Wawnet Inn sign crop over 4 s (rain streaks/foliage noise), showing no observable quadratic wind blow-out in vanilla gameplay; the `fscale = 1.0f` fix rests on algebraic protection under `bFixedStepInterp` rather than a runtime visual delta.

![Bug G-92 Z-Grab Spring Stiffness Triptych](triptych_zgrab_spring_240hz.png)
![Bug G-92 Z-Grab Spring Stiffness Blink GIF](blink_zgrab_spring_240hz.gif)
