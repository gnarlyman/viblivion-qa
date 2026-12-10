# G-91: High-FPS Physics (`bhkCharacterStateFlying`, Audit A-7) — Flying Acceleration, Gain & Landing Impulse

- **Status:** **OMITTED FROM `gnarlyman/viblivion#3` (`wt_high_fps_physics` @ `f9696bb` only; zero vanilla callers)**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-91` (Static Audit `A-7`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Flying Character State (Tier A) |
| **Status** | **OMITTED FROM PR #3 (`wt_high_fps_physics` @ `f9696bb` only; zero vanilla callers)** |
| **Evidence Level** | **Static / Algebraic Proof Only — Intentionally Omitted From PR #3** (vanilla `Oblivion.esm` has 0 runtime callers entering `HK_CHARACTER_FLYING`; `s_exotic_creatures_weapons` verifies 60 Hz parity only) |
| **Source Location** | `src/BSHavok/bhkCharacterStateFlying.cpp:19-65` |
| **Guarding Scenarios** | `s_exotic_creatures_weapons` (60 Hz parity) |

## What the Player Sees

Actors using `HK_CHARACTER_FLYING` accelerate and steer up to 4x faster per second at 240 FPS (`m_maxVelocityDelta = 20.0f`, unscaled `m_gain`), while their `FLYING -> ON_GROUND` touchdown vertical velocity (`-StepInfo.m_deltaTime * 3.0f`) is 4x weaker.

## Root Cause & Surgical Fix

- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `f9696bb`):** When `fRefStep - dt > 1e-3f`, scale `0 < m_gain < 1` via `1.0f - powf(1.0f - fGain, dt / fRefStep)`, scale `m_maxVelocityDelta` by `dt / fRefStep`, and use `fRefStep` for the one-shot landing impulse.

## Standalone `Oblivion64.exe` Reproduction Steps

No vanilla `Oblivion.esm` creature enters `HK_CHARACTER_FLYING` (even winged creatures such as Imps and Will-o-the-Wisps use `ON_GROUND` / `IN_AIR` states), so `bhkCharacterStateFlying.cpp` has **0 vanilla runtime callers** and was omitted from `preview/pr-high-fps-character-controller` (`gnarlyman/viblivion#3`) to avoid shipping un-exercised code without runtime verification. Reproducing requires a custom script/mod that forces `HK_CHARACTER_FLYING`.
