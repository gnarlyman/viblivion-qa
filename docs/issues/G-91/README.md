# G-91: High-FPS Physics (`bhkCharacterStateFlying`, Audit A-7) — Flying Acceleration, Gain & Landing Impulse

- **Status:** **RESOLVED PENDING [`new-coke/viblivion#115`](https://github.com/new-coke/viblivion/pull/115) MERGE (`f896df4`). Decided by reading the diff, not by a run, because no vanilla content reaches this state. Reopens if #115 is not merged.** `#92`, which omitted this fix, was closed without merge on 2026-12-15.

## 2026-12-15: decided by reading the `#115` diff

- **What `#115` (`f896df4`) does:** `Main.cpp`'s simulation loop sets `appTimer.fDelta = bhkWorld::QFixedStep()` (`1/60 s`) and `bhkWorld::SetClockStep(true)` (`fDeltaTime = 1/60`) for each tick. Frames between ticks run no simulation. `bhkCharacterController::Move` builds `StepInfo.m_deltaTime` from `pParams->fTime`, which is this fixed frame delta.
- **What the flying state gets:** `bhkCharacterStateFlying` therefore always runs with `m_deltaTime = 1/60`. That is the step its hardcoded `m_maxVelocityDelta = 20`, `m_gain` and the `-dt*3` landing impulse assume, as on Retail at 60 FPS. `#115` leaves `bhkCharacterStateFlying.cpp` unchanged.
- **Result:** the 240 FPS scaling error cannot happen, and the `f9696bb` compensation is not needed.
- **Limit:** no runtime test is possible on vanilla content.
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-91` (Static Audit `A-7`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Flying Character State (Tier A) |
| **Status** | **RESOLVED PENDING #115 MERGE (decided by reading the diff; see below)** |
| **Evidence Level** | **Static / Algebraic Proof Only — Intentionally Omitted From PR #92** (vanilla `Oblivion.esm` has 0 runtime callers entering `HK_CHARACTER_FLYING`; `s_exotic_creatures_weapons` verifies 60 Hz parity only) |
| **Source Location** | `src/BSHavok/bhkCharacterStateFlying.cpp:19-65` |
| **Guarding Scenarios** | `s_exotic_creatures_weapons` (60 Hz parity) |

## What the Player Sees

Actors using `HK_CHARACTER_FLYING` accelerate and steer up to 4x faster per second at 240 FPS (`m_maxVelocityDelta = 20.0f`, unscaled `m_gain`), while their `FLYING -> ON_GROUND` touchdown vertical velocity (`-StepInfo.m_deltaTime * 3.0f`) is 4x weaker.

## Root Cause & Surgical Fix

- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `f9696bb`):** When `fRefStep - dt > 1e-3f`, scale `0 < m_gain < 1` via `1.0f - powf(1.0f - fGain, dt / fRefStep)`, scale `m_maxVelocityDelta` by `dt / fRefStep`, and use `fRefStep` for the one-shot landing impulse.

## Standalone `Oblivion64.exe` Reproduction Steps

No vanilla `Oblivion.esm` creature enters `HK_CHARACTER_FLYING` (even winged creatures such as Imps and Will-o-the-Wisps use `ON_GROUND` / `IN_AIR` states), so `bhkCharacterStateFlying.cpp` has **0 vanilla runtime callers** and was omitted from `fix/havok-fps-unlock-gates` (`new-coke/viblivion#92`) to avoid shipping un-exercised code without runtime verification. Reproducing requires a custom script/mod that forces `HK_CHARACTER_FLYING`.
