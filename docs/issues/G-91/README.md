# G-91: High-FPS Physics (`bhkCharacterStateFlying`, Audit A-7) — Flying Acceleration, Gain & Landing Impulse

- **Status:** **STAGED (`wt_high_fps_physics` @ `f9696bb`) — Ready for PR**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-91` (Static Audit `A-7`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Flying Character State (Tier A) |
| **Status** | **STAGED (`E:\ViblivionQA\worktrees\wt_high_fps_physics`, branch `fix/high-fps-physics-audit` @ `f9696bb`)** — Stacked on `origin/main` (`9147eb3`) + PR #92 (`868ee95`) |
| **Evidence Level** | **Static / Algebraic Proof Only** (`s_exotic_creatures_weapons` verifies 60 Hz parity; flying state not isolated in multi-FPS matrix) |
| **Source Location** | `src/BSHavok/bhkCharacterStateFlying.cpp:19-65` |
| **Guarding Scenarios** | `s_exotic_creatures_weapons` (60 Hz parity) |

## What the Player Sees

Actors using `HK_CHARACTER_FLYING` accelerate and steer up to 4x faster per second at 240 FPS (`m_maxVelocityDelta = 20.0f`, unscaled `m_gain`), while their `FLYING -> ON_GROUND` touchdown vertical velocity (`-StepInfo.m_deltaTime * 3.0f`) is 4x weaker.

## Root Cause & Surgical Fix

- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `f9696bb`):** When `fRefStep - dt > 1e-3f`, scale `0 < m_gain < 1` via `1.0f - powf(1.0f - fGain, dt / fRefStep)`, scale `m_maxVelocityDelta` by `dt / fRefStep`, and use `fRefStep` for the one-shot landing impulse.

## Standalone `Oblivion64.exe` Reproduction Steps

Encounter flying creatures or modded flying actors at `iPresentInterval=0`, `iMaxFPS=240` vs `iMaxFPS=60`.
