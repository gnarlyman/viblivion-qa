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

Verified on unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60`) from both Level-1 New Game and `weye` saves (`no ~16 s manual walk or save-stat guesswork needed`):

1. **Teleport onto dry Talos Bridge:** Open `` ` `` and paste (`Ctrl+V`):
   ```text
   stopquest Tutorials
   stopquest MQ01
   tgm
   fw 00038EEE 1
   set gamehour to 12
   player.PositionWorld 6500 63424 1030 270 Tamriel
   ```
   Wait `~1.5 s` with `` ` `` closed so Talos Bridge finishes loading and you land cleanly on the flagstones.
2. **Pitch onto cobblestone seam & start hands-free `1.5 u/s` creep:** Reopen `` ` `` and paste (`Ctrl+V`, normalizes `Speed=40, Athletics=0` and all movement multipliers to `1.5 u/s`, aims down at `Angle X 55`, prints starting `X = 6500.00`, and holds `W` via `HoldKey 17`):
   ```text
   player.SetPos X 6500
   player.SetPos Y 63424
   player.SetAngle Z 270
   player.SetAngle X 55
   player.SetAV Speed 40
   player.SetAV Athletics 0
   SetGS fMoveCharWalkMin 1.5
   SetGS fMoveCharWalkMax 1.5
   SetGS fMoveNoWeaponMult 1.0
   SetGS fMoveRunMult 1.0
   SetGS fMoveRunAthleticsMult 0.0
   SetGS fMoveEncumEffect 0.0
   SetGS fMoveEncumEffectNoWea 0.0
   SetGS fMoveSneakMult 1.0
   player.GetPos X
   HoldKey 17
   ```
   Close `` ` `` and watch the cobblestone seam directly under the crosshair (`+`) for just **`~3 seconds`** (hands-free!), then reopen `` ` `` and paste (`Ctrl+V`):
   ```text
   ReleaseKey 17
   player.GetPos X
   ```
   *(Or slightly tilt an XInput analog thumbstick at `~1–2 u/s`.)*
3. **Observed results:**
   - **Before (`240 FPS`):** Character feet are **dead-frozen** on the cobblestones (`X: 6500.00 -> 6499.95–6499.96` in `3 s`; `dX = -4.99 u` over `18.4 s` in `s_phys_slow_creep_stillness`) until speed exceeds `2.4 u/s`.
   - **After (`240 FPS`, matching `60 FPS`):** Cobblestone seams glide smoothly backward immediately (`X: 6500.00 -> 6494.66–6494.99` in `3 s`; `dX = -33.98 u` over `18.4 s` in `V#7547`).

## Verification & Visual Evidence (`Base #107` -> `PR #92 #108`)

- `s_phys_slow_creep_stillness` (`1.5–1.8 u/s` forward walk on Talos Bridge, `f03640`):
  - **60 Hz (`#107` `V#7542` & PR #92 `#108` `V#7544`):** `X: 6469.74 -> 6436.41` (**`dX = -33.33 u`**).
  - **Base 240 Hz (`#107` `V#7543`, BEFORE):** `X: 6468.96 -> 6463.97` (**`dX = -4.99 u`**, 85% frozen; **`156,389 px`** diff vs Retail `R#7522`).
  - **PR #92 240 Hz (`#108` `V#7547`, AFTER):** `X: 6468.95 -> 6434.97` (**`dX = -33.98 u`**, restoring full creep speed; Retail diff drops to `48,253 px`, **`155,594 px`** improvement vs BEFORE).

![Bug G-89 Slow Creep Stillness Triptych](triptych_slow_creep_240hz.png)
![Bug G-89 Slow Creep Stillness Blink GIF](blink_slow_creep_240hz.gif)
