# G-85: High-FPS Physics (`Actor::DoTrap`, Audit A-1) — Continuous Traps Deal 75% Less DPS & 4x Weaker Pushback

- **Status:** **OPEN UPSTREAM (Draft — [`new-coke/viblivion#100`](https://github.com/new-coke/viblivion/pull/100), branch `fix/high-fps-traps-camera-turn` @ `1d5173b`, promoted from `gnarlyman/viblivion#5`)**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-85` (Static Audit `A-1`) |
| **Domain / Category** | Game Issue (`viblivion`) — `Oblivion/AI` vs `BSHavok` Fixed-Step Desync (Tier A) |
| **Status** | **OPEN UPSTREAM (Draft — [`new-coke/viblivion#100`](https://github.com/new-coke/viblivion/pull/100), branch `fix/high-fps-traps-camera-turn` @ `1d5173b`, promoted from `gnarlyman/viblivion#5`)** |
| **Evidence Level** | **Direct 240 Hz Before -> After Runtime Quantitative & Visual Proof** (`s_phys_traps_dps_pushback_ragdoll`: `6.06 -> 1.51 -> 6.06 HP`; `g85_vis7_*` 10 HP HUD bar test: **70.5% drained (`2.95 HP` left) at 60 Hz & 70.4% drained (`2.96 HP` left) at 240 Hz After** vs **23.5% drained (`7.65 HP` left) at 240 Hz Before**) |
| **Source Location** | `src/Oblivion/AI/Actor.cpp:11364-11435` |
| **Guarding Scenarios** | `s_phys_traps_dps_pushback_ragdoll`, `s_havok_alchemy_traps` |

## What the Player Sees

Standing inside continuous Ayleid poison-gas traps (`ARTrapGasCloud01`), magical damage barriers (`FXMQ09Barrier01`), or pushback hazard volumes drains **only 25% of expected health per second at 240 FPS** (`50%` at 120 FPS) under default `HAVOK:bPhysicsInterpolation=1` (and `33%` at 240 FPS under `bPhysicsInterpolation=0`), making lethal gas chambers harmless at high framerates and cutting continuous trap pushback velocity to `1/4` strength.

## Root Cause & Surgical Fix

- **Root Cause:** `TESTrapListener::Update` only runs inside `bhkWorld::Update()` on frames where Havok actually steps (`bhkWorld::iSteps > 0` — 60 Hz under `bPhysicsInterpolation=1`, or 80–120 Hz at 240 FPS under `bPhysicsInterpolation=0`). However, `Actor::DoTrap` multiplied continuous trap DPS (`fdamage`) and pushback (`fpushBack`) by `appTimer.GetSeconds()` (`1/240s` single render-frame delta) instead of `bhkWorld::QDeltaTime()` (`1/60s` Havok step delta), dropping 3 out of 4 frames of damage and latching a 4x smaller `0.5s` `SetVelocityModifier` pushback.
- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `3abaeb8`):** Scale continuous `fdamage` by `fTrapStep = (bhkWorld::QDeltaTime() > 0.0f) ? bhkWorld::QDeltaTime() : appTimer.GetSeconds()`, and scale continuous `fpushBack` by `max(fTrapStep, 1.0f / 60.0f)` when `(1.0f / 60.0f) - fTrapStep > 1e-3f`.

## Standalone `Oblivion64.exe` Reproduction Steps

Verified on unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60` in `Oblivion.ini`) from both a Level-1 New Game and `weye` saves (`2+`-line blocks auto-execute on `Ctrl+V` when PR `#102` is present; commands after `coc` stop because `coc` closes the console):

1. **Setup & teleport into Weye:** Ensure God Mode (`tgm`) is OFF. Open the console (`` ` ``) and paste (`Ctrl+V` — auto-runs all lines, normalizes max HP to `10.00` without triggering the low-HP `MQ01Script` popup, and loads `Weye`):
   ```text
   stopquest MQ01
   stopquest Tutorials
   player.SetAV Endurance 1
   player.SetAV Health 8
   player.ResetHealth
   coc Weye
   ```
2. **Spawn gas traps & run exposure:** Once Weye loads, reopen `` ` `` and paste (`Ctrl+V`, places 6 stacked `ARTrapGasCloud01` volumes and prints starting `Health = 10.00`):
   ```text
   player.placeatme 0004BC74 6 0 0
   player.GetAV Health
   ```
   Close `` ` ``, stand still inside the glowing gas for `~3.2 s` while watching the red HUD health bar, then reopen `` ` `` and paste (`Ctrl+V`, prints remaining HP and enables `tgm` so you stay alive):
   ```text
   player.GetAV Health
   tgm
   ```
3. **Observed results:**
   - **Before (`240 FPS`):** loses only `~24–29%` HP (`10.00 -> 7.12` Level-1 / `7.52` `weye`, `7.65` in `g85_vis7_*`), leaving the HUD red bar mostly full.
   - **After (`240 FPS`, matching `60 FPS`):** loses `~70–80%` HP (`10.00 -> 2.03` Level-1 / `2.64` `weye`, `2.96` in `g85_vis7_*` vs. `2.95` at `60 Hz`), draining most of the health bar.

## Verification & Visual Evidence (`main #103` -> `PR #100 #110`, plus `b96 -> b102` Matrix)

- **Low-HP HUD bar comparison (`g85_vis7_*`, `HarnessShot_19.563.png`, `10.00 HP` max):** `60 Hz` drains to **`2.95 HP`** (**70.5% drained**, `23 px` red bar remaining), `240 Hz Before` (`main #103`) drains only to **`7.65 HP`** (**23.5% drained**, `56 px` bar remaining), and `240 Hz After` (`PR #100 #110`) restores **`2.96 HP`** (**70.4% drained**, `23 px` bar remaining), shown with a **`2.8x` HUD Health Bar** zoom inset in both the triptych and blink GIF.
- **High-HP scenario & sweep parity:** `s_phys_traps_dps_pushback_ragdoll` reproduces the exact 4x DPS deficit (`6.06 HP` drained @ 60 Hz -> `1.51 HP` @ 240 Hz Before -> `6.06 HP` @ 240 Hz After), and the 73-scenario 60 Hz Retail parity sweep passes with zero regressions.
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [physics_fps_audit.md](../../reports/physics_fps_audit.md).

- **`s_phys_traps_dps_pushback_ragdoll` (`bPhysicsInterpolation=1`):** Baseline `b96` **6.06 HP (60 Hz) -> 4.04 HP (90 Hz) -> 3.03 HP (120 Hz) -> 2.52 HP (144 Hz) -> 1.51 HP (240 Hz) -> 3.93 HP (VRR)**; Fixed `b102` **6.06 / 6.06 / 6.06 / 6.06 / 6.06 / 6.06 HP** (`0.00 HP` error across every framerate).
- **`s_phys_traps_dps_pushback_ragdoll` (`bPhysicsInterpolation=0`):** Baseline `b96` **6.06 -> 6.07 -> 4.04 -> 3.03 -> 2.02 -> 4.49 HP**; Fixed `b102` **6.06 / 6.07 / 6.06 / 6.05 / 6.06 / 6.06 HP**.
- **60 Hz Regression Parity:** `0` regressions across 73 scenarios (`build_id=96` vs `102`).

![Bug G-85 Continuous Trap DPS Chart](plot_continuous_traps_dps.png)
![Bug G-85 Gas Trap HUD Triptych](triptych_gas_trap_dps_240hz.png)
![Bug G-85 Gas Trap HUD Blink GIF](blink_gas_trap_dps_240hz.gif)
