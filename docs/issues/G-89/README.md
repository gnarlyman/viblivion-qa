# G-89: High-FPS Physics (`bhkCharacterController`, Audit A-5) — Stillness Deadzone Freezes Creep up to `2.4 u/s` at 240 FPS

- **Status:** **OPEN UPSTREAM ([`new-coke/viblivion#92`](https://github.com/new-coke/viblivion/pull/92), branch `fix/havok-fps-unlock-gates` @ `8adf67d`, folded from `gnarlyman/viblivion#3`)**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-89` (Static Audit `A-5`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Character Stillness Gate (Tier A) |
| **Status** | **OPEN UPSTREAM ([`new-coke/viblivion#92`](https://github.com/new-coke/viblivion/pull/92), branch `fix/havok-fps-unlock-gates` @ `8adf67d`, folded from `gnarlyman/viblivion#3`)** |
| **Evidence Level** | **Direct 240 Hz Before -> After Runtime Quantitative & Visual Proof** (`s_phys_slow_creep_stillness`: Base `#107` `V#7543` stalls at `dX = -4.99 u` over 18.4 s (`156,389 px` vs Retail `R#7522`) -> PR #92 `#108` `V#7547` restores `-33.98 u` matching 60 Hz `V#7544` `-33.33 u` & Retail) |
| **Source Location** | `src/BSHavok/bhkCharacterController.cpp:2713-2722` |
| **Guarding Scenarios** | `s_phys_slow_creep_stillness`, `s_walk`, `s_g54_warehouse_moveto_probe`, `s_unlocked_fps_240hz_simulation_parity` |

## What the Player Sees

Light analog-stick tilt or heavy over-encumbrance creeping between `0.6 u/s` and `2.4 u/s` freezes the character completely in place at 240 FPS (`4.8 u/s` at 480 FPS).

## Root Cause & Surgical Fix

- **Root Cause:** `CloseTo(Displacement, NiPoint3::ZERO, 0.0099999998f)` tested per-frame displacement `v * dt < 0.01 u` against an unscaled 60 Hz distance constant (`0.01 u / (1/60s) = 0.6 u/s`).
- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `f9696bb`):** Scale the `0.0099999998f` tolerance by `pParams->fTime / fRefStep` when `pParams->fTime > 0.0f && fRefStep - pParams->fTime > 1e-3f`, preserving the exact `0.6 u/s` velocity threshold at all high framerates.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240`.
2. Either slightly tilt an XInput analog thumbstick (`~1–2 u/s`), OR test deterministically with keyboard via console (`New Game`, or hold `Shift+W` Walk so Always-Run doesn't override walk speed): first stand on the dry Talos Bridge (not in Lake Rumare water):
   ```text
   coc ICTalosBridge03
   player.SetPos X 6500
   player.SetPos Y 63424
   player.SetPos Z 1030
   player.SetAngle Z 270
   ```
   Close the console briefly (`~0.3s`) to land on the bridge cobblestones, then reopen `` ` `` and run:
   ```text
   SetGS fMoveCharWalkMin 1.5
   SetGS fMoveCharWalkMax 1.5
   SetGS fMoveNoWeaponMult 1.0
   SetGS fMoveRunMult 1.0
   SetGS fMoveRunAthleticsMult 0.0
   player.GetPos X
   ```
   Close `` ` ``, hold Walk forward (`Shift+W` — or `W` on a fresh Level-1 `Speed 40` save) for `~16s`, then check `player.GetPos X`. *(If testing on a higher-Speed leveled save with Always-Run active, also set `player.SetAV Speed 40` or lower `fMoveCharWalkMin/Max` to `~0.8` so final speed stays inside the `0.6–2.4 u/s` band.)*
3. **Broken behavior (before fix):** At 240 FPS, `bStill` locks character translation (`dX = -4.99 u` over 18.4 s in `s_phys_slow_creep_stillness` vs `-33.33 u` at 60 Hz) until speed exceeds `2.4 u/s` (4x higher than 60 Hz's `0.6 u/s` deadzone).

## Verification & Visual Evidence (`Base #107` -> `PR #92 #108`)

- `s_phys_slow_creep_stillness` (`1.5–1.8 u/s` forward walk on Talos Bridge, `f03640`):
  - **60 Hz (`#107` `V#7542` & PR #92 `#108` `V#7544`):** `X: 6469.74 -> 6436.41` (**`dX = -33.33 u`**).
  - **Base 240 Hz (`#107` `V#7543`, BEFORE):** `X: 6468.96 -> 6463.97` (**`dX = -4.99 u`**, 85% frozen; **`156,389 px`** diff vs Retail `R#7522`).
  - **PR #92 240 Hz (`#108` `V#7547`, AFTER):** `X: 6468.95 -> 6434.97` (**`dX = -33.98 u`**, restoring full creep speed; Retail diff drops to `48,253 px`, **`155,594 px`** improvement vs BEFORE).

![Bug G-89 Slow Creep Stillness Triptych](triptych_slow_creep_240hz.png)
![Bug G-89 Slow Creep Stillness Blink GIF](blink_slow_creep_240hz.gif)
