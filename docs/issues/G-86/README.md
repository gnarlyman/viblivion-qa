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
| **Evidence Level** | **Direct 240 Hz Before -> After Runtime Quantitative & Visual Proof** (`s_phys_arrow_long_drop`: Retail `R#7521`, Gates-only Base `#107` `V#7529` vs PR #92 `#108` `V#7538` -> `941 px` arrow shaft restoration onto chest strap; `s_phys_ballistic_arrow_drop_push_cam` `#107` `V#7577` -> `#108` `V#7581` `105,198 -> 49,123 px` vs Retail `R#7185`) |
| **Source Location** | `src/BSHavok/bhkCharacterController.cpp:2854-2874`, `src/BSHavok/bhkCharacterStateProjectile.cpp:78-87` |
| **Guarding Scenarios** | `s_phys_arrow_long_drop`, `s_phys_ballistic_arrow_drop_push_cam`, `s_bow_staves`, `s_phys_water_plunge_bob_arrow` |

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
2. Open the console (`` ` ``) from any save or New Game, equip a bow and arrows, place a stationary target down the dry Talos Bridge (`000281b2` at `X = 5750`), and move the player onto the bridge (`X = 7440`, out of Lake Rumare water so the bow can be drawn):
   ```text
   coc ICTalosBridge03
   tai
   player.additem 000733d9 1
   player.additem 00017829 20
   player.equipitem 000733d9
   player.equipitem 00017829
   prid 000281b2
   enable
   SetRestrained 1
   SetPos X 5750
   SetPos Y 63424
   SetPos Z 1024
   SetAngle Z 90
   player.SetPos X 7440
   player.SetPos Y 63424
   player.SetPos Z 1024
   player.SetAngle Z 270
   player.SetAngle X -2.2
   ```
3. Close the console without moving the mouse, hold Attack for ~`2s` to draw to full power and loose a Steel Arrow down the bridge (`1,690 u`), then walk/teleport near `X = 5790` to inspect the chest impact height.
4. **Broken behavior (before fix):** At 240 FPS, skipped Frame-1 projectile gravity drops long-flight arrows visibly lower (`~4.8–6.4 u` vertical drop / chest apron pin vs chest-strap parity at `iMaxFPS=60`).

## Verification & Visual Evidence (`Base #107` -> `PR #92 #108`)

- `s_phys_arrow_long_drop` (`f04645`, long-range ~`1,600 u` shot into restrained NPC `000281b2` on Talos Bridge): Before fix (`#107` `V#7529`), skipping Frame-1 gravity drops the pinned Steel Arrow lower on the NPC's leather apron; PR #92 (`#108` `V#7538`) lifts the impact shaft back up to 60 Hz Retail parity (`R#7521`), showing **`941` px** difference strictly on the arrow shaft (`y=275..445, x=290..435`).
- `s_phys_ballistic_arrow_drop_push_cam` (`f05220`): PR #92 (`#108` `V#7581`) cuts 240 Hz visual divergence vs Retail (`R#7185`) from **`105,198 px` (`#107` `V#7577`) -> `49,123 px`**, while maintaining exact `4995.74–4995.81 HP` arrow hit parity across all 6 rates (`60..240 Hz + VRR`).
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [G-88](../G-88/README.md).

![Bug G-86 Long-Range Arrow Drop Triptych](triptych_arrow_long_drop_240hz.png)
![Bug G-86 Long-Range Arrow Drop Blink GIF](blink_arrow_long_drop_240hz.gif)
