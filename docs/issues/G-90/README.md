# G-90: High-FPS Physics (`bhkBlendController` / `bhkBlendCollisionObject`, Audit A-6) — Ragdoll Knockdowns Drop to Zero & Blend Velocity Collapses

- **Status:** **OPEN UPSTREAM (Draft — [`new-coke/viblivion#99`](https://github.com/new-coke/viblivion/pull/99), branch `fix/high-fps-havok-ragdoll-spring` @ `1f824bb`, promoted from `gnarlyman/viblivion#4`)**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-90` (Static Audit `A-6`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Ragdoll / Blend Collision Sync (Tier A) |
| **Status** | **OPEN UPSTREAM (Draft — [`new-coke/viblivion#99`](https://github.com/new-coke/viblivion/pull/99), branch `fix/high-fps-havok-ragdoll-spring` @ `1f824bb`, promoted from `gnarlyman/viblivion#4`)** |
| **Evidence Level** | **Direct Before -> After Runtime Quantitative & Visual Proof** (`s_phys_knockdown_ragdoll` across both `bPhysicsInterpolation=1` & `0` on `main #103` vs PR #99 `#109` & Retail `R#7527`) |
| **Source Location** | `src/BSHavok/bhkBlendController.cpp:373-385`, `src/BSHavok/bhkBlendCollisionObject.cpp:486-501` |
| **Guarding Scenarios** | `s_phys_knockdown_ragdoll`, `s_combat_knockback_ragdoll_block`, `s_phys_traps_dps_pushback_ragdoll` |

## What the Player Sees

1. Fatigue collapse, paralysis, or melee knockdown (`DoKnockDown`) skips the initial `0x1600` (`P_WEAPON`) body knockdown force on **75% of frames at 240 FPS** (`bPhysicsInterpolation=1`) or **50% of frames** (`bPhysicsInterpolation=0`), throwing weapon-bearing actors violently off-balance/midair instead of letting them collapse straight down to their knees in place.
2. Under `bPhysicsInterpolation=0` at `>120 FPS`, animated blend ragdoll bones collapse their Havok linear/angular keyframe velocity by **120x** on every non-stepping odd frame right before the next Havok step.

## Root Cause & Surgical Fix

- **Root Cause:** `bhkBlendController::DoKnockDown` passed `bhkWorld::fDeltaTime` (`0.0f` on non-stepping render frames!) to `ApplyForce`, and `bhkBlendCollisionObject::hktoNiTransform` fell back to `finvDelta = 1.0f` (`1.0 s` step!) whenever `fdelta == 0.0f && !bFixedStepInterp`.
- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `bbf74f5`):** Pass `bhkWorld::QFixedStep()` in `DoKnockDown` when `bhkWorld::bFixedStepInterp || (1/60) - bhkWorld::fDeltaTime > 1e-3f`, and use `1.0f / (bhkWorld::QFixedStep() * 0.5f)` for sub-60 Hz zero-step blend frames in `hktoNiTransform`.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240`.
2. Load any save (or after starting a New Game and finishing character creation), open the console (`` ` ``), enter an interior (e.g., `coc Weye`), enable `tgm` so he doesn't kill a low-HP character while drawing his sword, spawn a weapon-equipped Bandit (`player.placeatme 0003DC47 1 110 0`), select him by clicking in console and equip an Iron Longsword + trigger combat (`additem 00000C0C 1`, `equipitem 00000C0C`, `setav health 5000`, `startcombat player`). *(Note: `setav fatigue -50` only alters base fatigue while current fatigue remains positive; use `forceav fatigue -50` to drop `Actor::GetFatigue() < 0` and immediately invoke `DoKnockDown` while his weapon is drawn.)*
3. Close console briefly, re-open console on the Bandit, run `forceav fatigue -50`, close console, and observe the knockdown collapse.
4. **Broken behavior (before fix):** With `0x1600` (`P_WEAPON`) attached and `DoKnockDown` / `hktoNiTransform` seeing `bhkWorld::fDeltaTime == 0.0f` on 3 out of 4 frames at 240 FPS, the Bandit violently rebounds/flings midair instead of collapsing straight down to his knees in place (`iMaxFPS=60` / Retail).

## Verification & Visual Evidence (`main #103` -> `PR #99 #109`)

- `s_phys_knockdown_ragdoll` (`f02503` visual collapse & `f02470` peak throw log, deterministic weapon-bearing Bandit `forceav fatigue -50` knockdown):
  - **60 Hz (`#103` `V#7530` & PR #99 `#109` `V#7533`):** Bandit collapses cleanly onto his knees in place (`GetPos: (3.46, -16.71, -79.04)`).
  - **main 240 Hz (`#103` `V#7531` `bPhysicsInterpolation=1`, BEFORE):** Bandit flings violently off-balance (`GetPos: (-0.63, -24.81, -79.17)`, **`27,139 px`** diff vs Retail `R#7527` at `f02503`, `46,930 px` at `f02470`). Under `bPhysicsInterpolation=0` (`V#7532`), horizontal throw worsens to `(-9.15, -25.95)`.
  - **PR #99 240 Hz (`#109` `V#7534` `bPhysicsInterpolation=1` & `V#7535` `bPhysicsInterpolation=0`, AFTER):** Bandit collapses cleanly onto his knees in place matching Retail/60 Hz (`GetPos: (3.41, -22.97, -79.17)` / `(3.47, -22.93, -79.17)` — **`0.06 u`** spread across interp modes; diff vs Retail drops **`27,139 -> 12,226 px`** at `f02503` with **`27,634 px`** shift vs BEFORE, and `46,930 -> 12,278 px` at `f02470`).
- *(Metric correction note: Previous `G-90` notes cited `s_combat_knockback_ragdoll_block`'s `27.33 u -> 0.08 u` Phase-3 change, which is dominated by live combat RNG (`startcombat` swing rolls) rather than an isolated deterministic `DoKnockDown` comparison; `s_phys_knockdown_ragdoll` above provides the deterministic, RNG-free repro.)*

![Bug G-90 Knockdown Ragdoll Triptych](triptych_knockdown_ragdoll_240hz.png)
![Bug G-90 Knockdown Ragdoll Blink GIF](blink_knockdown_ragdoll_240hz.gif)
