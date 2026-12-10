# G-93: High-FPS Physics (`bhkCharacterController` / `OnGround`, Audit A-9) — Midair Landing Hover-Ooze & Slope Speed Drift

- **Status:** **OPEN UPSTREAM ([`new-coke/viblivion#92`](https://github.com/new-coke/viblivion/pull/92), branch `fix/havok-fps-unlock-gates` @ `8adf67d`, folded from `gnarlyman/viblivion#3`)**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-93` (Static Audit `A-9`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Character Landing & OnGround Slope Integration (Tier A) |
| **Status** | **OPEN UPSTREAM ([`new-coke/viblivion#92`](https://github.com/new-coke/viblivion/pull/92), branch `fix/havok-fps-unlock-gates` @ `8adf67d`, folded from `gnarlyman/viblivion#3`)** |
| **Evidence Level** | **Direct Before -> After Runtime Quantitative & Visual Proof** (`s_phys_hover_ooze_landing`, `s_phys_slope_uphill_drift`, `s_phys_jump_slope_fall_damage`, `s_phys_mounted_horse_gallop_turn_jump_slope` across 60–240 Hz + VRR) |
| **Source Location** | `src/BSHavok/bhkCharacterController.h:633-634`, `src/BSHavok/bhkCharacterController.cpp:837-840, 1586-1589, 2945-3036`, `src/Oblivion/AI/MiddleHighProcess.cpp:3459-3461`, `src/BSHavok/bhkCharacterStateOnGround.cpp:74-98` |
| **Guarding Scenarios** | `s_phys_hover_ooze_landing`, `s_phys_slope_uphill_drift`, `s_phys_jump_slope_fall_damage`, `s_phys_mounted_horse_gallop_turn_jump_slope` |

## What the Player Sees

1. **Midair landing hover-ooze:** At 120–240 FPS, landing from any jump or drop off a ledge slams on invisible brakes **`~6–8.7 u` (`~12 cm`) in midair above the floor** and slowly oozes down over **`0.7–1.05 seconds`** before the camera and feet finally settle onto the ground.
2. **Walkable slope speed drift:** Running or riding a horse up a `25–35°` hill or ramp climbs noticeably **faster at 240 FPS than at 60 FPS** (`+11.63 u` drift over a `1.5s` climb; correspondingly slower going downhill).

## Root Cause & Surgical Fix

1. `hkCharacterProxy::refreshManifold` queries `getClosestPoints` up to `1.25 m` (`~8.75 Ni u`), setting `SUPPORT2` (`0x200`) and switching `HK_CHARACTER_IN_AIR -> HK_CHARACTER_ON_GROUND` while `bsupported == false` (still airborne). At 240 Hz, `if (bStill && GetState() != 2) OutVelocity(2) = 0.0f` zeroes vertical velocity `6–8.7 u` in midair. Carrying a bounded `fHighFpsLandingTime = 1/60s - dt` window across unsupported `SUPPORT2` transition substeps (cleared immediately on true floor contact, `SetPosition`, or `SetLinearVelocity`) eliminates hover-ooze without disturbing `> 47°` steep-embankment `SUPPORT2` parking (see [R-16](../R-16/README.md)).
2. In `bhkCharacterStateOnGround::Update`, `calculateMovement` (`m_gain = 1.0f`) outputs slope-tangent velocity, but line 80 overwrites `OutVelocity(2) = muInput.m_currentVelocity(2)` and adds `g * dt`, yielding steady-state slope speed `V - |g|*(sin theta / cos^2 theta)*dt`. Preserving `fGravStep = 1/60s` on walkable slopes (`bMovingInput && bTrulySupported && fabsf(fSlopeDesiredVelZ) > 1e-3f`) above 60 Hz restores exact 60 Hz slope speed.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240`.
2. **Midair landing hover-ooze (`G-93a`):** Open the console (`` ` ``) from any save or New Game and first place the character on Talos Bridge (out of Lake Rumare water) before lifting them to `Z = 1950`:
   ```text
   coc ICTalosBridge03
   tgm
   player.SetPos X 6140
   player.SetPos Y 63424
   player.SetPos Z 1030
   ```
   Close the console briefly (`~0.3s`) so the player lands cleanly on the stone deck (`Z = 1023.90`), reopen `` ` ``, run `player.SetPos Z 1950`, close the console without touching movement keys, and watch the landing.
   - **Broken behavior (before fix):** Right before reaching the cobblestones (`~8.7 u` in midair), the fall abruptly stops and visibly oozes downward for `~1.05s` (`Z = 1032.56` -> `1023.90`) instead of snapping cleanly onto the deck as at `iMaxFPS=60`.
3. **Walkable uphill slope drift (`G-93b`):** Open `` ` `` and run:
   ```text
   coc ICTalosBridge03
   tgm
   player.SetPos X 3560
   player.SetPos Y 64260
   player.SetPos Z 80
   player.SetAngle Z 270
   ```
   Close `` ` `` to settle onto the Weye hillside, then sprint straight uphill (`Shift+W` or analog full-forward) for `~1.8–2.0s` and check `player.GetPos Z` / `X`. (Alternatively, mount Bay Horse `0004e28f` via `prid 0004e28f` -> `enable` -> `moveto player` and ride uphill.)
   - **Broken behavior (before fix):** At 240 FPS, running/riding uphill climbs farther and higher (`+11.18 u` higher Z in `1.8s` standalone sprint; `+11.63 u` mounted drift over `1.5s`) than at `iMaxFPS=60`.

## Verification & Visual Evidence (`Base #107` -> `PR #92 #108`, plus 6-rate Matrix)

- **Isolated Bridge Landing (`s_phys_hover_ooze_landing`, `Z = 1950 -> 1023.90`):** Base `#107` (`V#7553`) hovers for **`1.04 s`** (`27.17–28.21 s`, **`dZ = +8.41 u`** at `dt = 1.50 s`, **`+6.26 u`** at shot `f02477`, `122,352 px` vs Retail `R#7524`); PR #92 `#108` (`V#7555`) touches down immediately at **`dZ = 0.00 u`** matching 60 Hz (`#108` `V#7554`) and Retail (`72,069 px` vs Retail, **`153,652 px`** difference vs BEFORE).
- **Isolated Uphill Foot Slope Run (`s_phys_slope_uphill_drift`, `f02384`):** 60 Hz (`V#7560`/`V#7563`) stops at `(2279.34, 64282.96, 477.68)`; Base 240 Hz (`#107` `V#7562`) overshoots uphill to `(2209.95, 64280.32, 504.69)` (**`+69.39 u` horizontal / `+27.01 u` vertical**); PR #92 240 Hz (`#108` `V#7565`) closes horizontal drift by **71.6%** to `(2259.61, 64280.50, 486.00)` (**`+8.32 u` Z**, `187,144 px` visual shift vs BEFORE). *(Per-frame trajectory inspection confirms PR #92 240 Hz tracks 60 Hz slope speed within `3.3 u` = `0.48%` over the `683 u` open hillside climb before `60 Hz` clips a hillside boulder edge at `x=2490` for ~`1.5` extra frames due to a 1-frame initial key-start offset.)*

![Bug G-93a Midair Landing Hover-Ooze Triptych](triptych_hover_ooze_240hz.png)
![Bug G-93a Midair Landing Hover-Ooze Blink GIF](blink_hover_ooze_240hz.gif)
![Bug G-93b Uphill Slope Drift Triptych](triptych_slope_uphill_240hz.png)
![Bug G-93b Uphill Slope Drift Blink GIF](blink_slope_uphill_240hz.gif)

### Multi-FPS Matrix Summary (`build_id=96` -> `build_id=102`)

- **Bridge fall (`Z = 1950 -> 1023.90` in `s_phys_jump_slope_fall_damage`):** Baseline `b96` 240 Hz braked in midair at `Z = 1032.56 u` (`GetPos: Z = 1027.27` still floating after `2.3s`, `max_pos_drift = 8.27 u`); Fixed `b102` 240 Hz touches down cleanly onto **`Z = 1023.90 u` (`0.00 u` touchdown error, `max_pos_drift = 3.99 u`)**.
- **Mounted horse `28–32°` hill climb (`s_phys_mounted_horse_gallop_turn_jump_slope`):** Baseline `b96` drift climbed monotonically **`4.12 u` (90 Hz) -> `7.60 u` (120 Hz, FAIL) -> `9.34 u` (144 Hz, FAIL) -> `11.63 u` (240 Hz, FAIL)**; Fixed `b102` converged to **`0.39 / 1.45 / 1.09 / 1.27 / 1.14 u` (PASS across all 6 rates + VRR, ~9x reduction)**.

![Bug G-93 Midair Landing Hover-Ooze & Walkable Slope Drift](plot_landing_hover_ooze_and_slope.png)
