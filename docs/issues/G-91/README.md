# G-91: High-FPS Physics (`bhkCharacterStateFlying`, Audit A-7) — Flying Acceleration, Gain & Landing Impulse

- **Status:** **RESOLVED PENDING [`new-coke/viblivion#115`](https://github.com/new-coke/viblivion/pull/115) MERGE (`f896df4`). Runtime-verified on 2026-12-16 with a QA-only patch that forces the player into the flying state (see "Runtime check"). Reopens if #115 is not merged.** `#92`, which omitted this fix, was closed without merge on 2026-12-15.

## 2026-12-16: Runtime check

- **Setup:** no vanilla content enters `HK_CHARACTER_FLYING`. A QA-only diagnostic patch adds `[HAVOK] iDiagForceFlying` to `bhkCharacterController::Move`:
  - `1` forces the player's controller into the flying state on every step;
  - `2` requests the vanilla `FLYING -> ON_GROUND` landing once;
  - the patch publishes the step `dt`, the velocity after the state update and the landing step's vertical velocity change as INI values.
- **Patch files:** [`diag_force_flying_04cedf5.patch`](diag_force_flying_04cedf5.patch) and [`diag_force_flying_f896df4.patch`](diag_force_flying_f896df4.patch). The patch is the same in both, with only the conflict context resolved. Never upstream it.
- **Builds:**
  - before: `04cedf5` + diag (`95b65e9`) = build `176`;
  - after: `#115` `f896df4` + diag (`43a0341`) = build `177`.
- **Script:** [`g91_flying_repro.txt`](g91_flying_repro.txt) (`@fps 240`) and [`g91_flying_repro_60.txt`](g91_flying_repro_60.txt) (`@fps 60`). The player walks west at a fixed 200 u/s with Acrobatics 20 (flying gain 0.2), holds for 1 s, releases, coasts for 1 s, then lands.
- **Runs:** `run-viblivion s_repro_idle_long --shim --shim-fps 60|240 --no-load-pause --no-retail-clock`. All 8 runs had `headless_active=true`, and every `Repro.log` reported PASS for its sanity check (flying steps > 0).
- **Results:** velocities are Havok units/s, distances are game units, and VelX is negative because the player walks west.

| Build | FPS | Runs | step dt | VelX at 50 ms / 100 ms / 1 s | Hold distance | VelX 50 ms after release | Coast distance | Landing dVz |
|---|---|---|---|---|---|---|---|---|
| 176 before | 60 | `V#9839`, `V#9843` | 0.0167 | -5.46 / -11.77 / -27.56 | 169.92 | -24.95 | 28.94 | 2.4525 |
| 176 before | 240 | `V#9842`, `V#9846` | **0.0042** | **-19.72 / -26.19 / -27.10** | **194.18** | **-17.12** | **12.55** | **0.6131** |
| 177 after (#115) | 60 | `V#9841`, `V#9845` | 0.0167 | -5.46 / -11.77 / -27.56 | 169.92 | -24.95 | 28.94 | 2.4525 |
| 177 after (#115) | 240 | `V#9840`, `V#9844` | 0.0167 | -5.46 / -11.77 / -27.56 | 169.92 | -24.95 | 28.94 | 2.4525 |

- **Repeatability:** the two runs in each cell matched to every printed digit.
- **Before (the bug):** at 240 FPS the flying state ran 4 times as many steps (120 instead of 30 in 0.5 s).
  - It reached 72% of walking speed after 50 ms, against 20% at 60 FPS.
  - It travelled 24 u further during the hold and coasted 12.5 u instead of 28.9 u.
  - The landing velocity change was exactly 1/4 of the 60 FPS value (`0.6131` against `2.4525`).
- **After (`#115`):** at 240 FPS the flying state ran with `dt = 1/60`, and every value matched 60 FPS within `1e-4`, the print precision.
- **Verdict:** **fixed by `#115`**.
- **Limits:**
  - The flying state was forced on the player on dry ground. The underwater branch (`rPosition.z + height <= fWaterHeight`, with no gravity) was not exercised, but `#115` feeds it the same fixed `dt`.
  - No Retail comparison was possible, because Retail cannot be forced into this state.
- **Raw logs:** kept outside the repo, in the session scratchpad (`w6\`).

## 2026-12-15: decided by reading the `#115` diff

- **What `#115` (`f896df4`) does:** `Main.cpp`'s simulation loop sets `appTimer.fDelta = bhkWorld::QFixedStep()` (`1/60 s`) and `bhkWorld::SetClockStep(true)` (`fDeltaTime = 1/60`) for each tick. Frames between ticks run no simulation. `bhkCharacterController::Move` builds `StepInfo.m_deltaTime` from `pParams->fTime`, which is this fixed frame delta.
- **What the flying state gets:** `bhkCharacterStateFlying` therefore always runs with `m_deltaTime = 1/60`. That is the step its hardcoded `m_maxVelocityDelta = 20`, `m_gain` and the `-dt*3` landing impulse assume, as on Retail at 60 FPS. `#115` leaves `bhkCharacterStateFlying.cpp` unchanged.
- **Result:** the 240 FPS scaling error cannot happen, and the `f9696bb` compensation is not needed.
- **Limit:** no runtime test is possible on vanilla content. The 2026-12-16 runtime check above uses a QA-only forcing patch instead.
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-91` (Static Audit `A-7`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Flying Character State (Tier A) |
| **Status** | **RESOLVED PENDING #115 MERGE (runtime-verified with a QA-only forcing patch; see "Runtime check")** |
| **Evidence Level** | **Runtime, forced state:** builds `176` and `177`, `V#9839`–`V#9846`, 2 runs per cell. Vanilla `Oblivion.esm` still has 0 runtime callers entering `HK_CHARACTER_FLYING`. |
| **Source Location** | `src/BSHavok/bhkCharacterStateFlying.cpp:19-65` |
| **Guarding Scenarios** | `s_exotic_creatures_weapons` (60 Hz parity) |

## What the Player Sees

Actors using `HK_CHARACTER_FLYING` accelerate and steer up to 4x faster per second at 240 FPS (`m_maxVelocityDelta = 20.0f`, unscaled `m_gain`), while their `FLYING -> ON_GROUND` touchdown vertical velocity (`-StepInfo.m_deltaTime * 3.0f`) is 4x weaker.

## Root Cause & Surgical Fix

- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `f9696bb`):** When `fRefStep - dt > 1e-3f`, scale `0 < m_gain < 1` via `1.0f - powf(1.0f - fGain, dt / fRefStep)`, scale `m_maxVelocityDelta` by `dt / fRefStep`, and use `fRefStep` for the one-shot landing impulse.

## Standalone `Oblivion64.exe` Reproduction Steps

No vanilla `Oblivion.esm` creature enters `HK_CHARACTER_FLYING` (even winged creatures such as Imps and Will-o-the-Wisps use `ON_GROUND` / `IN_AIR` states), so `bhkCharacterStateFlying.cpp` has **0 vanilla runtime callers** and was omitted from `fix/havok-fps-unlock-gates` (`new-coke/viblivion#92`) to avoid shipping un-exercised code without runtime verification. Reproducing requires a custom script/mod that forces `HK_CHARACTER_FLYING`.
