# G-90: High-FPS Physics (`bhkBlendController` / `bhkBlendCollisionObject`, Audit A-6) — Ragdoll Knockdowns Drop to Zero & Blend Velocity Collapses

- **Status:** **RESOLVED PENDING #115 MERGE — see 2026-12-15 entry below**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-90` (Static Audit `A-6`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Ragdoll / Blend Collision Sync (Tier A) |
| **Status** | **RESOLVED PENDING #115 MERGE — see 2026-12-15 entry below** |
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

Verified on unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60`) from both Level-1 New Game and `weye` saves **under default `bPhysicsInterpolation=1` (as well as `=0`)** *(uses persistent Aelwin Merowald `00185fe1` via `prid` — zero manual console mouse clicking)*:

- **(a) Warp to sunlit Talos Bridge, spawn/aggro armed Aelwin (`00185fe1`), & trigger `DoKnockDown`:** Toggle **1st-person view (`R` if in 3rd-person)** so your character model never blocks Aelwin in front of you. Open `` ` ``, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if your save started outdoors`), paste Block 2 & close `` ` `` for `~1 s` so he draws his sword, then paste Block 3 (`auto-runs via prid`):
- **(b) Console commands (`Ctrl+V`):**
  ```text
  stopquest Tutorials
  stopquest MQ01
  tgm
  player.PositionWorld 6200 63424 1024 4.7124 Tamriel
  fw 00038EEE 1
  set gamehour to 12
  ```
  Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, and paste:
  ```text
  player.SetPos X 6200
  player.SetPos Y 63424
  player.SetPos Z 1024
  player.SetAngle Z 270
  player.SetAngle X 0
  prid 00185fe1
  enable
  SetRestrained 0
  moveto player
  SetPos X 6060
  SetPos Y 63424
  SetPos Z 1024
  SetAngle Z 90
  additem 00000C0C 1
  equipitem 00000C0C
  forceav health 5000
  startcombat player
  ```
  Close `` ` `` briefly (`~1 s`) so Aelwin draws his Iron Longsword (`P_WEAPON` attached), then reopen `` ` ``, paste Block 3 (`forceav` is required because `setav` keeps current fatigue positive), and close `` ` `` right away:
  ```text
  prid 00185fe1
  forceav fatigue -50
  ```
- **(c) Observed results:**
  - **Before (`240 FPS`, `bPhysicsInterpolation=1` or `=0`):** Aelwin violently flings/leaps high into midair with arms & legs splayed (`s_phys_knockdown_ragdoll` `V#7531` `(-0.63, -24.81)`, `27,139 px` vs. Retail `R#7527`).
  - **After (`240 FPS`, matching `60 FPS`):** Collapses smoothly straight onto his knees in place on the cobblestones (`(3.41, -22.97)` / `(3.47, -22.93)` across `bPhysicsInterpolation=1/0`, matching `60 Hz` & Retail).

## Verification & Visual Evidence (`main #103` -> `PR #99 #109`)

- `s_phys_knockdown_ragdoll` (`f02503` visual collapse & `f02470` peak throw log, deterministic weapon-bearing Bandit `forceav fatigue -50` knockdown):
  - **60 Hz (`#103` `V#7530` & PR #99 `#109` `V#7533`):** Bandit collapses cleanly onto his knees in place (`GetPos: (3.46, -16.71, -79.04)`).
  - **main 240 Hz (`#103` `V#7531` `bPhysicsInterpolation=1`, BEFORE):** Bandit flings violently off-balance (`GetPos: (-0.63, -24.81, -79.17)`, **`27,139 px`** diff vs Retail `R#7527` at `f02503`, `46,930 px` at `f02470`). Under `bPhysicsInterpolation=0` (`V#7532`), horizontal throw worsens to `(-9.15, -25.95)`.
  - **PR #99 240 Hz (`#109` `V#7534` `bPhysicsInterpolation=1` & `V#7535` `bPhysicsInterpolation=0`, AFTER):** Bandit collapses cleanly onto his knees in place matching Retail/60 Hz (`GetPos: (3.41, -22.97, -79.17)` / `(3.47, -22.93, -79.17)` — **`0.06 u`** spread across interp modes; diff vs Retail drops **`27,139 -> 12,226 px`** at `f02503` with **`27,634 px`** shift vs BEFORE, and `46,930 -> 12,278 px` at `f02470`).
- *(Metric correction note: Previous `G-90` notes cited `s_combat_knockback_ragdoll_block`'s `27.33 u -> 0.08 u` Phase-3 change, which is dominated by live combat RNG (`startcombat` swing rolls) rather than an isolated deterministic `DoKnockDown` comparison; `s_phys_knockdown_ragdoll` above provides the deterministic, RNG-free repro.)*

![Bug G-90 Knockdown Ragdoll Triptych](triptych_knockdown_ragdoll_240hz.png)
![Bug G-90 Knockdown Ragdoll Blink GIF](blink_knockdown_ragdoll_240hz.gif)

## 2026-12-15: tested against new-coke/viblivion#115

- `#92` and `#99`, which carried the earlier fix, were closed without merge on 2026-12-15. [#115](https://github.com/new-coke/viblivion/pull/115) (fixed-60 Hz simulation) replaces them.
- Builds: `163` = `main` `04cedf5` + `#115` `f896df4`; control `164` = `main` `04cedf5`. `s_repro_idle_long`, `--shim` at the script's FPS.
- **Result:** **FIXED BY [#115](https://github.com/new-coke/viblivion/pull/115) `f896df4`** — Aelwin flung midair in **6/6** `main` 240 FPS runs, **0/6** on #115 (drops in place, as at 60 FPS). Screenshots checked. Reopens if #115 is not merged.
- **Runs:** [`1_g90.txt`](../../repro/pr99/1_g90.txt) 240: main V#9635/9637/9639/9641/9705/9707, #115 V#9636/9638/9640/9642/9706/9708; 60: V#9643 / V#9644
- **Re-verify on merge:** rerun on the merged `main` when `#115` merges or its head changes.
