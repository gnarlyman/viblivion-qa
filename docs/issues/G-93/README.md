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

Verified on unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60` in `Oblivion.ini`) from both Level-1 New Game and `weye` saves (`2+`-line blocks auto-execute on `Ctrl+V` with PR `#102`):

1. **Midair landing hover-ooze (`G-93a`):**
   - **(a)** Open `` ` `` and paste (`Ctrl+V` — warps onto dry sunlit Talos Bridge flagstones without entering Lake Rumare):
     ```text
     stopquest Tutorials
     stopquest MQ01
     tgm
     fw 00038EEE 1
     set gamehour to 12
     player.PositionWorld 6140 63424 1030 270 Tamriel
     ```
     Wait `~1.5 s` with `` ` `` closed so `"Loading area..."` clears and your feet settle onto `Z = 1023.90`.
   - **(b)** Reopen `` ` ``, paste (`Ctrl+V`), and close `` ` `` hands-off:
     ```text
     player.SetPos Z 1950
     player.SetAngle Z 270
     ```
   - **(c) Observed results:**
     - **Before (`240 FPS`):** Hits an invisible midair cushion `~8.7 u` above the deck (`Z = 1030.3–1032.6` at `1.9 s`) and oozes downward for `~1.04 s` before resting at `1023.90`.
     - **After (`240 FPS`, matching `60 FPS`):** Falls cleanly straight onto the flagstones (`1023.90`) with `0.00 s` hover-ooze.

2. **Walkable uphill slope drift (`G-93b` — wide-open Weye grassy hillside, zero walls/piers/rocks):**
   - **(a)** Switch to 3rd-person view (`R` if needed) to watch the climb up toward Weye cottage. Open `` ` `` and paste (`Ctrl+V` — normalizes stats across ANY save and places you squarely at the bottom of the unobstructed grassy hillside):
     ```text
     stopquest Tutorials
     stopquest MQ01
     tgm
     fw 00038EEE 1
     set gamehour to 12
     player.SetAV Speed 40
     player.SetAV Athletics 0
     SetGS fMoveNoWeaponMult 1.0
     SetGS fMoveRunMult 1.5
     SetGS fMoveRunAthleticsMult 0.0
     SetGS fMoveEncumEffect 0.0
     SetGS fMoveEncumEffectNoWea 0.0
     player.PositionWorld 2280 64900 175 270 Tamriel
     ```
     Wait `~1.5 s` with `` ` `` closed for `"Loading area..."` to finish.
   - **(b)** Reopen `` ` `` and paste (`Ctrl+V` — locks straight uphill `Angle Z 270` and climbs hands-free via `HoldKey 17`):
     ```text
     player.SetAngle Z 270
     player.SetAngle X 8
     HoldKey 17
     ```
     Let your character climb hands-free for **`~4 seconds`** toward Weye cottage, then reopen `` ` `` and paste (`Ctrl+V`):
     ```text
     ReleaseKey 17
     player.GetPos X
     player.GetPos Z
     ```
     *(Or mount Bay Horse `0004e28f` via `prid 0004e28f` -> `enable` -> `moveto player` and ride uphill.)*
   - **(c) Observed results:**
     - **Before (`240 FPS`):** Climbs noticeably faster and higher uphill (`s_phys_slope_uphill_drift` `V#7743`: **`X = 1935.25, Z = 444.39`**, **`+18.08 u` horizontal / `+13.21 u` vertical overshoot** vs. `60 Hz`; live unshimmed `240 Hz`: `X = 1919.5, Z = 452.2` vs. `60 Hz` `1936.2–1937.9, Z = 438.8–439.8`).
     - **After (`240 FPS`, matching `60 FPS`):** Eliminates **`93.1%` horizontal / `95.6%` vertical drift** (`V#7745`: **`X = 1952.08, Z = 431.76`** vs. Retail `R#7741` & `60 Hz` `V#7744` `X = 1953.33, Z = 431.18`; live unshimmed `240 Hz`: `X = 1936.8–1937.2, Z = 439.2–439.4`, `96–98%` drift removed).

## Verification & Visual Evidence (`Base #107` -> `PR #92 #108`, plus 6-rate Matrix)

- **Isolated Bridge Landing (`s_phys_hover_ooze_landing`, `Z = 1950 -> 1023.90`):** Base `#107` (`V#7553`) hovers for **`1.04 s`** (`27.17–28.21 s`, **`dZ = +8.41 u`** at `dt = 1.50 s`, **`+6.26 u`** at shot `f02477`, `122,352 px` vs Retail `R#7524`); PR #92 `#108` (`V#7555`) touches down immediately at **`dZ = 0.00 u`** matching 60 Hz (`#108` `V#7554`) and Retail (`72,069 px` vs Retail, **`153,652 px`** difference vs BEFORE).
- **Isolated Uphill Foot Slope Run (`s_phys_slope_uphill_drift`, unobstructed Weye hillside `f03174`, `Speed 40, Athletics 0`):** Retail `60 Hz` (`R#7741`), Base `60 Hz` (`V#7742`), and PR `#92` `60 Hz` (`V#7744`) all finish at **`(1953.33, 64911.66, 431.18)`**; Base `240 Hz BEFORE` (`V#7743`) overshoots uphill to **`(1935.25, 64901.94, 444.39)`** (**`+18.08 u` horizontal / `+13.21 u` vertical**, `222,979 px` vs Retail / `230,944 px` vs `60 Hz`); PR `#92` `240 Hz AFTER` (`V#7745`) closes drift by **93.1% X / 95.6% Z** to **`(1952.08, 64912.05, 431.76)`** (**`+1.25 u` X / `+0.58 u` Z**, `210,570 px` visual shift vs BEFORE, rock horizon restored from `y=176 px` back onto the `y=168 px` reference line).

![Bug G-93a Midair Landing Hover-Ooze Triptych](triptych_hover_ooze_240hz.png)
![Bug G-93a Midair Landing Hover-Ooze Blink GIF](blink_hover_ooze_240hz.gif)
![Bug G-93b Uphill Slope Drift Triptych](triptych_slope_uphill_240hz.png)
![Bug G-93b Uphill Slope Drift Blink GIF](blink_slope_uphill_240hz.gif)

### Multi-FPS Matrix Summary (`build_id=96` -> `build_id=102`)

- **Bridge fall (`Z = 1950 -> 1023.90` in `s_phys_jump_slope_fall_damage`):** Baseline `b96` 240 Hz braked in midair at `Z = 1032.56 u` (`GetPos: Z = 1027.27` still floating after `2.3s`, `max_pos_drift = 8.27 u`); Fixed `b102` 240 Hz touches down cleanly onto **`Z = 1023.90 u` (`0.00 u` touchdown error, `max_pos_drift = 3.99 u`)**.
- **Mounted horse `28–32°` hill climb (`s_phys_mounted_horse_gallop_turn_jump_slope`):** Baseline `b96` drift climbed monotonically **`4.12 u` (90 Hz) -> `7.60 u` (120 Hz, FAIL) -> `9.34 u` (144 Hz, FAIL) -> `11.63 u` (240 Hz, FAIL)**; Fixed `b102` converged to **`0.39 / 1.45 / 1.09 / 1.27 / 1.14 u` (PASS across all 6 rates + VRR, ~9x reduction)**.

![Bug G-93 Midair Landing Hover-Ooze & Walkable Slope Drift](plot_landing_hover_ooze_and_slope.png)
