# G-90: High-FPS Physics (`bhkBlendController` / `bhkBlendCollisionObject`, Audit A-6) — Ragdoll Knockdowns Drop to Zero & Blend Velocity Collapses

- **Status:** **STAGED (`wt_high_fps_physics` @ `bbf74f5`) — Ready for PR**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-90` (Static Audit `A-6`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Ragdoll / Blend Collision Sync (Tier A) |
| **Status** | **STAGED (`E:\ViblivionQA\worktrees\wt_high_fps_physics`, branch `fix/high-fps-physics-audit` @ `bbf74f5`)** — Stacked on `origin/main` (`9147eb3`) + PR #92 (`868ee95`) |
| **Evidence Level** | **Direct Before -> After Runtime Quantitative Proof** (`s_combat_knockback_ragdoll_block` across both `bPhysicsInterpolation=1` and `0` at `60/90/120/144/240 Hz` + `VRR`) |
| **Source Location** | `src/BSHavok/bhkBlendController.cpp:375-384`, `src/BSHavok/bhkBlendCollisionObject.cpp:488-499` |
| **Guarding Scenarios** | `s_combat_knockback_ragdoll_block`, `s_phys_traps_dps_pushback_ragdoll` |

## What the Player Sees

1. Fatigue collapse, paralysis, or melee knockdown (`DoKnockDown`) randomly applies **zero initial knockdown force on 75% of frames at 240 FPS** (`bPhysicsInterpolation=1`) or **50% of frames** (`bPhysicsInterpolation=0`), causing knocked-down actors to slump straight down instead of being propelled backward.
2. Under `bPhysicsInterpolation=0` at `>120 FPS`, animated blend ragdoll bones collapse their Havok linear/angular keyframe velocity by **120x** on every non-stepping odd frame right before the next Havok step.

## Root Cause & Surgical Fix

- **Root Cause:** `bhkBlendController::DoKnockDown` passed `bhkWorld::fDeltaTime` (`0.0f` on non-stepping render frames!) to `ApplyForce`, and `bhkBlendCollisionObject::hktoNiTransform` fell back to `finvDelta = 1.0f` (`1.0 s` step!) whenever `fdelta == 0.0f && !bFixedStepInterp`.
- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `bbf74f5`):** Pass `bhkWorld::QFixedStep()` in `DoKnockDown` when `bhkWorld::bFixedStepInterp || (1/60) - bhkWorld::fDeltaTime > 1e-3f`, and use `1.0f / (bhkWorld::QFixedStep() * 0.5f)` for sub-60 Hz zero-step blend frames in `hktoNiTransform`.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240`.
2. Open the console, spawn or target an NPC (`coc weye`, `prid 00185fe1`), and trigger repeated fatigue/push knockdowns (`PushActorAway 00185fe1 25` or `setav fatigue -50` during combat).
3. **Broken behavior (before fix):** On 3 out of 4 frames at 240 FPS, `DoKnockDown`'s `0x1600` initial body force multiplies by `bhkWorld::fDeltaTime == 0.0f`, dropping the initial knockdown force impulse completely.

## Verification (`build_id=96` -> `build_id=102`)

- `s_combat_knockback_ragdoll_block` (`interp=1` & `0`): multi-FPS drift improved from **`27.33 u` (120 Hz) / `27.26 u` (240 Hz) / `27.20 u` (VRR)** on `build_id=96` down to **`0.08 u` (120 Hz) / `0.01 u` (240 Hz) / `0.05 u` (VRR)** on `build_id=102`.
