# G-92: High-FPS Physics (`bhkWindListener` / `hkMouseSpringAction`, Audit A-8) — Quadratic Wind Gusts & Stiff Grab Spring

- **Status:** **STAGED (`wt_high_fps_physics` @ `bbf74f5`) — Ready for PR**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-92` (Static Audit `A-8`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Wind Listener & Havok MouseSpring (Tier A) |
| **Status** | **STAGED (`E:\ViblivionQA\worktrees\wt_high_fps_physics`, branch `fix/high-fps-physics-audit` @ `bbf74f5`)** — Stacked on `origin/main` (`9147eb3`) + PR #92 (`868ee95`) |
| **Evidence Level** | **Static / Algebraic Proof Only** (`s_havok_alchemy_traps` & `s_wave4_traps_hinges_oblivion_shaders` verify 60 Hz parity; sub-60 Hz spring & multi-step hitch gust verified statically) |
| **Source Location** | `src/BSHavok/bhkWindListener.cpp:36-45`, `src/Havok/sdk/include/physics/hkutilities/mousespring/hkMouseSpringAction.cpp:52-88` |
| **Guarding Scenarios** | `s_havok_alchemy_traps`, `s_wave4_traps_hinges_oblivion_shaders` |

## What the Player Sees

1. Under `bPhysicsInterpolation=1`, whenever a frame hitch triggers `N >= 2` Havok catch-up substeps (`afTime = N/60s`), `bhkWindListener` multiplied wind force by `N + 1` *on top of* `applyForce(afTime, ...)`, causing a sudden quadratic `N*(N+1)` wind spike on hanging signs and ragdolls.
2. Under `bPhysicsInterpolation=0` above 120 FPS (`dt = 1/120s`), Z-key object grabbing and Telekinesis (`hkMouseSpringAction`) applied unscaled per-step `m_objectDamping`, `m_springElasticity * invDt`, and `m_springDamping`, making grabbed clutter noticeably stiffer and over-damped compared to 60 Hz.

## Root Cause & Surgical Fix

- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `bbf74f5`):**
  1. Under `bhkWorld::bFixedStepInterp`, keep `fscale = 1.0f` because `afTime = isteps * fMaxStepTime` already accounts for catch-up duration.
  2. In `hkMouseSpringAction::applyAction`, when `fRefStep - stepInfo.m_deltaTime > 1e-3f`, scale `m_objectDamping` via `powf(m_objectDamping, dt / fRefStep)`, `m_springElasticity` by `(dt / fRefStep)^2`, and `m_springDamping` via `1 - powf(1 - m_springDamping, dt / fRefStep)`.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0`, `iMaxFPS=240`, and `[HAVOK] bPhysicsInterpolation=0`.
2. `coc weye`, look at a tabletop bottle or bowl, hold `Z` (Grab) and flick the mouse left/right.
3. **Broken behavior (before fix):** Under `bPhysicsInterpolation=0` at 240 FPS, grabbed items snap stiffly with heavy damping compared to `iMaxFPS=60` or `bPhysicsInterpolation=1`.
