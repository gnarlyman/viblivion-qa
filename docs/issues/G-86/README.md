# G-86: High-FPS Physics (`bhkCharacterStateProjectile`, Audit A-2) — Ballistic Arrow Drop Drift & Guided Gain

- **Status:** **OPEN UPSTREAM ([`new-coke/viblivion#92`](https://github.com/new-coke/viblivion/pull/92), branch `fix/havok-fps-unlock-gates` @ `8adf67d`, folded from `gnarlyman/viblivion#3`)**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-86` (Static Audit `A-2`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Projectile Character Controller (Tier A) |
| **Status** | **OPEN UPSTREAM ([`new-coke/viblivion#92`](https://github.com/new-coke/viblivion/pull/92), branch `fix/havok-fps-unlock-gates` @ `8adf67d`, folded from `gnarlyman/viblivion#3`)** |
| **Evidence Level** | **Direct 240 Hz Before -> After Runtime Quantitative & Visual Proof** (`s_phys_arrow_long_drop`: Retail `R#7711`, Gates-only Base `#107` `V#7712` vs PR #92 `#108` `V#7713` & 60 Hz parity `V#7714` -> restores arrow from missing under the upper wooden plank onto `TargetHeavy01` (`00000CED`) at `0.11 px` lateral parity (`438 px` target ROI diff vs BEFORE, `443 px` Retail vs BEFORE); `s_phys_ballistic_arrow_drop_push_cam` `#107` `V#7577` -> `#108` `V#7581` `105,198 -> 49,123 px` vs Retail `R#7185`) |
| **Source Location** | `src/BSHavok/bhkCharacterController.cpp:2854-2874`, `src/BSHavok/bhkCharacterStateProjectile.cpp:78-87` |
| **Guarding Scenarios** | `s_phys_arrow_long_drop`, `s_phys_ballistic_arrow_drop_push_cam`, `s_bow_staves`, `s_phys_water_plunge_bob_arrow` |

## What the Player Sees

Over `1.5–3.1s` long-range bow shots, arrows drop `~3–6 u` lower at 240 FPS than at 60 FPS (for example, at `4,550 u` / `T ~ 3.06 s`, dropping `~2.96 u` vertically = `~16.8 u` along a `-10°` trajectory, enough to miss underneath an elevated wooden plank target completely), and guided/acrobatics projectile gain (`0 < m_gain < 1`) steers ~4x faster per second.

## Root Cause & Surgical Fix

- **Root Cause:** `bhkCharacterStateProjectile::Update` skips gravity on Frame 1 (`fVelocityX < -1e8f`), integrating `z(T) = v_{z0}*T + 0.5*g*T*(T - dt)`. PR #47 compensated `HK_CHARACTER_IN_AIR` (`!bStateOnly`) but missed the `bStateOnly` (`QProjectile()`) branch in `bhkCharacterController::Move`. Additionally, `muInput.m_gain = arInput.fAcrobatics` at line 75 was unscaled per frame.
- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `f9696bb`):**
  1. Pre-shift `rVelocity(2)` by `-0.5f * fGravZ * fGravity * (1/60 - dt)` during `MoveAsProjectile(dt)` above `fWaterHeight` and restore `rVelocity(2)` afterward when `(1/60) - dt > 1e-3f`.
  2. Scale `0 < m_gain < 1` via `1.0f - powf(1.0f - fGain, dt / fRefStep)`.
  *(Note: `bhkCharacterStateProjectile.cpp:89` `mul4(fFallTime)` was proven to be a False Positive — see [R-14](../R-14/README.md).)*

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240`.
2. Open the console (`` ` ``) from any save or New Game, equip an Arena Steel Bow (`000733d9`) and Iron Arrows (`00017829`) at `Marksman=0` / `Luck=0`, warp to Talos Bridge (`coc ICTalosBridge03`), and move to the target placement spot:
   ```text
   tgm
   player.additem 000733d9 1
   player.additem 00017829 20
   player.equipitem 000733d9
   player.equipitem 00017829
   player.setav marksman 0
   player.setav luck 0
   coc ICTalosBridge03
   ```
   Once loaded on Talos Bridge, move to the target placement coordinates:
   ```text
   player.SetPos X 3500
   player.SetPos Y 63424
   player.SetPos Z 1024
   player.SetAngle Z 0
   player.SetAngle X 0
   ```
3. Close the console briefly (`` ` ``) and reopen it (`` ` ``) so `player` attaches in `WeyeExterior` at `X = 3500`, then spawn the static wooden archery target (`TargetHeavy01` `00000CED`) and move `4,550 u` east to fire:
   ```text
   player.placeatme 00000CED 1 0 0
   player.SetPos X 8050
   player.SetPos Y 63424
   player.SetPos Z 1024
   player.SetAngle Z 270
   player.SetAngle X -7.95
   ```
4. Close the console without moving the mouse, hold Attack for `>= 2.5 s` (full draw) and release, wait `~4 s` for impact, then inspect up close:
   ```text
   player.SetPos X 3552
   player.SetPos Y 63424
   player.SetPos Z 1024
   player.SetAngle Z 270
   player.SetAngle X 24
   ```
5. **Broken behavior (before fix):** At 240 FPS, skipped Frame-1 projectile gravity drops the arrow `~2.96 u` lower (`~16.8 u` along the `-10°` descent path) so it **misses underneath the upper hanging plank** and drops onto the lower hanging plank, whereas at `iMaxFPS=60` (and after PR #92) it pierces the upper wooden plank cleanly at identical `(X, Y)` coordinates.

## Verification & Visual Evidence (`Base #107` -> `PR #92 #108`)

- `s_phys_arrow_long_drop` (`f04365`, `4,550 u` full-draw shot at `Angle X -7.95` onto 100% static `TargetHeavy01` `00000CED`): Retail 60 Hz (`R#7711`) and PR #92 60 Hz (`V#7714`) stick cleanly into the upper wooden plank (`10 px` target-zone diff) with fletching hovering above the lower plank; Base 240 Hz (`#107` `V#7712`) misses completely underneath the upper plank onto the lower plank (`443 px` diff vs `R#7711`); PR #92 240 Hz (`#108` `V#7713`) restores the shot back into the upper plank at exact 60 Hz lateral parity (`x_mean = 334.12 vs 334.01 px`, `0.11 px` delta; `438 px` target-ROI restoration vs `V#7712`). Verified directly in standalone `Oblivion64.exe` at `iMaxFPS=240` without `--shim`.
- `s_phys_ballistic_arrow_drop_push_cam` (`f05220`): PR #92 (`#108` `V#7581`) cuts 240 Hz visual divergence vs Retail (`R#7185`) from **`105,198 px` (`#107` `V#7577`) -> `49,123 px`**, while maintaining exact `4995.74–4995.81 HP` arrow hit parity across all 6 rates (`60..240 Hz + VRR`).
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [G-88](../G-88/README.md).

![Bug G-86 Long-Range Arrow Drop Triptych](triptych_arrow_long_drop_240hz.png)
![Bug G-86 Long-Range Arrow Drop Blink GIF](blink_arrow_long_drop_240hz.gif)
