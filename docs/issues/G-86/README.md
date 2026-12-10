# G-86: High-FPS Physics (`bhkCharacterStateProjectile`, Audit A-2) — Ballistic Arrow Drop Drift & Guided Gain

- **Status:** **STAGED (`wt_high_fps_physics` @ `f9696bb`) — Ready for PR**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-86` (Static Audit `A-2`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Projectile Character Controller (Tier A) |
| **Status** | **STAGED (`E:\ViblivionQA\worktrees\wt_high_fps_physics`, branch `fix/high-fps-physics-audit` @ `f9696bb`)** — Stacked on `origin/main` (`9147eb3`) + PR #92 (`868ee95`) |
| **Evidence Level** | **240 Hz Matrix Executed (`b102`) Without Isolated `shim_state.jsonl` Projectile-Trajectory Probe Delta** (`s_phys_ballistic_arrow_drop_push_cam` `660 u` bow hit passes across all 6 rates; Frame-1 gravity cancellation & `m_gain` scaling backed by algebraic proof) |
| **Source Location** | `src/BSHavok/bhkCharacterController.cpp:2811-2858`, `src/BSHavok/bhkCharacterStateProjectile.cpp:75-87` |
| **Guarding Scenarios** | `s_phys_ballistic_arrow_drop_push_cam`, `s_bow_staves`, `s_phys_water_plunge_bob_arrow` |

## What the Player Sees

Over `1.5–2.0s` long-range bow shots, arrows drop `~4.8–6.4 u` lower at 240 FPS than at 60 FPS, and guided/acrobatics projectile gain (`0 < m_gain < 1`) steers ~4x faster per second.

## Root Cause & Surgical Fix

- **Root Cause:** `bhkCharacterStateProjectile::Update` skips gravity on Frame 1 (`fVelocityX < -1e8f`), integrating `z(T) = v_{z0}*T + 0.5*g*T*(T - dt)`. PR #47 compensated `HK_CHARACTER_IN_AIR` (`!bStateOnly`) but missed the `bStateOnly` (`QProjectile()`) branch in `bhkCharacterController::Move`. Additionally, `muInput.m_gain = arInput.fAcrobatics` at line 75 was unscaled per frame.
- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `f9696bb`):**
  1. Pre-shift `rVelocity(2)` by `-0.5f * fGravZ * fGravity * (1/60 - dt)` during `MoveAsProjectile(dt)` above `fWaterHeight` and restore `rVelocity(2)` afterward when `(1/60) - dt > 1e-3f`.
  2. Scale `0 < m_gain < 1` via `1.0f - powf(1.0f - fGain, dt / fRefStep)`.
  *(Note: `bhkCharacterStateProjectile.cpp:89` `mul4(fFallTime)` was proven to be a False Positive — see [R-14](../R-14/README.md).)*

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240`.
2. Open the console (`` ` ``), equip a bow and arrows (`player.additem 000733d9 1`, `player.additem 00017829 20`, `player.equipitem 000733d9`, `player.equipitem 00017829`), `coc ICTalosBridge03`, fix aim pitch (`player.SetAngle Z 270`, `player.SetAngle X -3.6`), and fire an arrow down the bridge span toward a distant target.
3. **Broken behavior (before fix):** At 240 FPS, long-flight arrows impact up to ~`5–6 u` lower on distant targets than an identical fixed-angle shot at 60 FPS (`iMaxFPS=60`).

## Verification

- `s_phys_ballistic_arrow_drop_push_cam` (`build_id=102`): `660 u` ballistic bow shot (`SetAngle X -3.6`) hits persistent NPC `000281b2` identically across all 6 rates (`GetAV Health = 4995.78 / 4995.81 / 4995.74 / 4995.79 / 4995.76 / 4995.76 HP` from `5000.0 HP`).
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [G-88](../G-88/README.md).
