# G-89: High-FPS Physics (`bhkCharacterController`, Audit A-5) — Stillness Deadzone Freezes Creep up to `2.4 u/s` at 240 FPS

- **Status:** **STAGED (`wt_high_fps_physics` @ `f9696bb`) — Ready for PR**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-89` (Static Audit `A-5`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Character Stillness Gate (Tier A) |
| **Status** | **STAGED (`E:\ViblivionQA\worktrees\wt_high_fps_physics`, branch `fix/high-fps-physics-audit` @ `f9696bb`)** — Stacked on `origin/main` (`9147eb3`) + PR #92 (`868ee95`) |
| **Evidence Level** | **Static / Algebraic Proof Only** (no isolated gamepad micro-creep probe in `s_phys_*`; 60 Hz & 240 Hz regression parity verified across 408 matrix runs + 73-scenario sweep) |
| **Source Location** | `src/BSHavok/bhkCharacterController.cpp:2690-2716` |
| **Guarding Scenarios** | `s_walk`, `s_g54_warehouse_moveto_probe`, `s_unlocked_fps_240hz_simulation_parity` |

## What the Player Sees

Light analog-stick tilt or heavy over-encumbrance creeping between `0.6 u/s` and `2.4 u/s` freezes the character completely in place at 240 FPS (`4.8 u/s` at 480 FPS).

## Root Cause & Surgical Fix

- **Root Cause:** `CloseTo(Displacement, NiPoint3::ZERO, 0.0099999998f)` tested per-frame displacement `v * dt < 0.01 u` against an unscaled 60 Hz distance constant (`0.01 u / (1/60s) = 0.6 u/s`).
- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `f9696bb`):** Scale the `0.0099999998f` tolerance by `pParams->fTime / fRefStep` when `pParams->fTime > 0.0f && fRefStep - pParams->fTime > 1e-3f`, preserving the exact `0.6 u/s` velocity threshold at all high framerates.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0`, `iMaxFPS=240`, and a connected XInput gamepad.
2. Slightly deflect the left thumbstick just past the input deadzone so the character creeps at `~1–2 u/s`.
3. **Broken behavior (before fix):** At 240 FPS, the character's feet animate slightly while translation stays locked (`bStill = true`) until stick deflection exceeds `2.4 u/s` (4x higher speed than at 60 FPS).
