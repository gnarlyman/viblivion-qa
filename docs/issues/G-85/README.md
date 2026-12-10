# G-85: High-FPS Physics (`Actor::DoTrap`, Audit A-1) — Continuous Traps Deal 75% Less DPS & 4x Weaker Pushback

- **Status:** **STAGED (`wt_high_fps_physics` @ `3abaeb8`) — Ready for PR**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-85` (Static Audit `A-1`) |
| **Domain / Category** | Game Issue (`viblivion`) — `Oblivion/AI` vs `BSHavok` Fixed-Step Desync (Tier A) |
| **Status** | **STAGED (`E:\ViblivionQA\worktrees\wt_high_fps_physics`, branch `fix/high-fps-physics-audit` @ `3abaeb8`)** — Stacked on `origin/main` (`9147eb3`) + PR #92 (`868ee95`) |
| **Evidence Level** | **Direct Before -> After Runtime Quantitative Proof** (`2/2` sub-defects covered in `b96` vs `b102` matrix) |
| **Source Location** | `src/Oblivion/AI/Actor.cpp:11364-11435` |
| **Guarding Scenarios** | `s_phys_traps_dps_pushback_ragdoll`, `s_havok_alchemy_traps` |

## What the Player Sees

Standing inside continuous Ayleid poison-gas traps (`ARTrapGasCloud01`), magical damage barriers (`FXMQ09Barrier01`), or pushback hazard volumes drains **only 25% of expected health per second at 240 FPS** (`50%` at 120 FPS) under default `HAVOK:bPhysicsInterpolation=1` (and `33%` at 240 FPS under `bPhysicsInterpolation=0`), making lethal gas chambers harmless at high framerates and cutting continuous trap pushback velocity to `1/4` strength.

## Root Cause & Surgical Fix

- **Root Cause:** `TESTrapListener::Update` only runs inside `bhkWorld::Update()` on frames where Havok actually steps (`bhkWorld::iSteps > 0` — 60 Hz under `bPhysicsInterpolation=1`, or 80–120 Hz at 240 FPS under `bPhysicsInterpolation=0`). However, `Actor::DoTrap` multiplied continuous trap DPS (`fdamage`) and pushback (`fpushBack`) by `appTimer.GetSeconds()` (`1/240s` single render-frame delta) instead of `bhkWorld::QDeltaTime()` (`1/60s` Havok step delta), dropping 3 out of 4 frames of damage and latching a 4x smaller `0.5s` `SetVelocityModifier` pushback.
- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `3abaeb8`):** Scale continuous `fdamage` by `fTrapStep = (bhkWorld::QDeltaTime() > 0.0f) ? bhkWorld::QDeltaTime() : appTimer.GetSeconds()`, and scale continuous `fpushBack` by `max(fTrapStep, 1.0f / 60.0f)` when `(1.0f / 60.0f) - fTrapStep > 1e-3f`.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240` in `Oblivion.ini`.
2. Load any save (or start a New Game), open the console (`` ` ``), and run:
   ```text
   coc weye
   player.setav health 500
   player.ResetHealth
   player.placeatme 0004BC74 1 0 0
   ```
   *(Make sure God Mode `tgm` is off; spawns `ARTrapGasCloud01` (`0004BC74`) directly on the player.)*
3. Close the console, stand still inside the green gas cloud for 3 seconds, then open the console and run `player.GetAV Health`.
4. **Broken behavior (before fix):** At 240 FPS, health drops only ~`1.5 HP` (health bar barely moves), compared to ~`6.1 HP` at 60 FPS (`iMaxFPS=60`).

## Verification & Visual Evidence (`build_id=96` -> `build_id=102`)

- **`s_phys_traps_dps_pushback_ragdoll` (`bPhysicsInterpolation=1`):** Baseline `b96` **6.06 HP (60 Hz) -> 4.04 HP (90 Hz) -> 3.03 HP (120 Hz) -> 2.52 HP (144 Hz) -> 1.51 HP (240 Hz) -> 3.93 HP (VRR)**; Fixed `b102` **6.06 / 6.06 / 6.06 / 6.06 / 6.06 / 6.06 HP** (`0.00 HP` error across every framerate).
- **`s_phys_traps_dps_pushback_ragdoll` (`bPhysicsInterpolation=0`):** Baseline `b96` **6.06 -> 6.07 -> 4.04 -> 3.03 -> 2.02 -> 4.49 HP**; Fixed `b102` **6.06 / 6.07 / 6.06 / 6.05 / 6.06 / 6.06 HP**.
- **60 Hz Regression Parity:** `0` regressions across 73 scenarios (`build_id=96` vs `102`).

![Bug A-1 Continuous Trap DPS Chart](plot_continuous_traps_dps.png)
![Bug A-1 Gas Trap HUD Triptych](triptych_gas_trap_dps_240hz.png)
![Bug A-1 Gas Trap HUD Blink GIF](blink_gas_trap_dps_240hz.gif)
