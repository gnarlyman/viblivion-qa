# Bug G-86 — Long-Range High-Arc Arrow Drop (`bhkCharacterStateProjectile` Frame-1 Gravity & Drag)

## Issue Classification

- **Category:** Game Issue (`new-coke/viblivion`)
- **Sub-Category:** High-FPS Physics / Havok Projectile Step (`bhkCharacterController` / `bhkCharacterStateProjectile`)
- **Status:** **OPEN UPSTREAM — Fix submitted in [`new-coke/viblivion#92`](https://github.com/new-coke/viblivion/pull/92)** (verified on unified branch `8adf67d` / `build_id=108` vs `preview-pr92-havok-gates-base` `4b58ef2` / `build_id=107`)
- **Severity:** Gameplay / Combat Physics
- **Evidence Level:** **Strong — Confirmed in `--shim` lockstep (`R#7717`, `V#7718`–`V#7720`) AND Interactive Standalone `Oblivion64.exe` (`240 Hz`, `g86_standalone_107` vs `g86_standalone_108`)**

---

## What the Player Sees

On long-range high-arc bow shots (`~18.76 s` flight time, `-75.0°` elevation across `~7,288 u` horizontal on Talos Bridge, `Marksman = 0`, `Luck = 0`, full-draw Steel Bow + Iron Arrow), a `240 Hz` player drops **`~18.1 u` lower vertically** (`~4.85 u` shorter horizontal range at `-75.0°` descent) than at `60 Hz`:

- **`Retail 60 Hz` (`R#7717`) / `PR #92 60 Hz` (`V#7720`) / `PR #92 240 Hz AFTER` (`V#7719`):** All three impale the center of the upper horizontal beam of static `TargetHeavy01` (`00000CED`) identically above `y = 272` (`x_mean = 329.70` / `328.93` / `328.96 px`, towering upright from `y = 114..269`, `0 px` ROI diff between `R#7717` and `V#7720`, `0.03 px` lateral delta between `V#7720` and `V#7719`).
- **`Base 240 Hz BEFORE` (`V#7718`):** Misses the entire top beam completely (`0` arrow pixels above `y = 272`, top beam empty, no `Iron Arrow` pickup prompt) and drops onto the bridge cobblestones seen below the top beam inside the target frame window (`y = 274..304` below `hline_y = 272`, **`841 px` diff vs `PR #92 240 Hz`** and **`989 px` diff vs `Retail 60 Hz`**).

---

## Visual Proof (60 Hz vs 240 Hz BEFORE vs 240 Hz AFTER)

| Triptych (`1.65x Target & Gap` inset, `hline_y=272`) | Blink Comparison (`BEFORE` -> `AFTER` -> `Retail 60 Hz`) |
| --- | --- |
| ![G-86 Triptych](triptych_arrow_long_drop_240hz.png) | ![G-86 Blink](blink_arrow_long_drop_240hz.gif) |

- Scenario: [`scenarios/scripts/s_phys_arrow_long_drop.txt`](../../../scenarios/scripts/s_phys_arrow_long_drop.txt) (`# shot: arrow_wall_closeup @5468`).
- Runs (`640x480`):
  - `R#7717` (`Retail 60 Hz`, `build_id=100`): pins center of top wooden beam (`x_mean = 329.70 px`, `y = 114..269`).
  - `V#7718` (`Base 240 Hz BEFORE`, `build_id=107`, `--shim --shim-fps 240`): misses top beam completely (`0` px above `y = 272`), drops onto bridge cobblestones inside the window below `y = 272` (`841 px` diff vs `V#7719`, `989 px` vs `R#7717`, `913 px` vs `V#7720`).
  - `V#7719` (`PR #92 240 Hz AFTER`, `build_id=108`, `--shim --shim-fps 240`): pins center of top wooden beam (`x_mean = 328.96 px`, `y = 119..269`, `0.03 px` horizontal offset vs `PR #92 60 Hz`).
  - `V#7720` (`PR #92 60 Hz AFTER`, `build_id=108`, `--shim --shim-fps 60`): `0 px` ROI diff vs `Retail 60 Hz` (`x_mean = 328.93 px`).

---

## Root Cause & Fix

- **Root Cause (`src/BSHavok/bhkCharacterController.cpp:2854-2874`, `src/BSHavok/bhkCharacterStateProjectile.cpp:78-87, 109-113`):**
  - `bhkCharacterController::step` skips Frame-1 gravity in `bhkCharacterStateProjectile` (`z = v0*t + 0.5*g*t*(t - dt)`), creating a `dt`-proportional vertical velocity deficit of `0.5 * |g_arrow| * T * (dt_60 - dt_240)` over long flights (`~18.1 u` vertical drop over `T ~ 18.76 s` -> `~4.85 u` horizontal shortfall at `-75.0°`).
  - In addition, `bhkCharacterStateProjectile`'s velocity-damping factor lacked frame-time exponent scaling (`powf(1.0f - fGain, dt / fRefStep)`).
- **Upstream Fix (`new-coke/viblivion#92`):** Scales projectile velocity damping continuously to `1/60 s` and compensates the Frame-1 skipped gravity tick (`0.5 * |g| * (1/60 - dt)`) so 240 Hz projectile drop matches 60 Hz.

---

## Standalone `Oblivion64.exe` Reproduction Steps

Verified on standalone unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60` in `Oblivion.ini`) from both a Level-1 New Game and `weye` saves (`2+`-line pastes auto-execute on `Ctrl+V` when PR `#102` is present):

1. **Equip bow & warp to Talos Bridge:** Toggle 1st-person view (`R` if in 3rd-person). Open the console (`` ` ``) and paste (`Ctrl+V`, equips Steel Bow + Iron Arrows with `Marksman=0, Luck=0` and loads `ICTalosBridge03`):
   ```text
   stopquest Tutorials
   stopquest MQ01
   tai
   player.additem 000733d9 1
   player.additem 00017829 30
   player.equipitem 000733d9
   player.equipitem 00017829
   player.SetAV Marksman 0
   player.SetAV Luck 0
   coc ICTalosBridge03
   ```
2. **Anchor target point (`X = 4300`):** Once Talos Bridge loads, reopen `` ` `` and paste (`Ctrl+V`), then close and reopen `` ` `` briefly (`~0.3 s`) so the player settles cleanly at `Z = 1023.90`:
   ```text
   fw 00038EEE 1
   set gamehour to 12
   player.SetPos X 4300
   player.SetPos Y 63424
   player.SetPos Z 1024
   player.SetAngle Z 0
   player.SetAngle X 0
   ```
3. **Place archery target & move to firing line (`X = 11588`):** Paste (`Ctrl+V`, places static `TargetHeavy01` `00000CED` and aims `-75.0°` West):
   ```text
   player.placeatme 00000CED 1 0 0
   player.SetPos X 11588
   player.SetPos Y 63424
   player.SetPos Z 1024
   player.SetAngle Z 270
   player.SetAngle X -75.0
   ```
4. **Fire & inspect:** Close `` ` `` and wait `~2 s` for `"Loading area..."` to finish. Make sure your Steel Bow is drawn in hand (press `F` once if sheathed), hold **Left Mouse Button for `>= 2.5 s`** (full draw) without moving the mouse, release cleanly, and wait `~21 s` for the `~18.76 s` high-arc flight to land. Reopen `` ` `` and paste (`Ctrl+V`; press `F` after closing to lower your bow):
   ```text
   player.SetPos X 4354
   player.SetPos Y 63424
   player.SetPos Z 1024
   player.SetAngle Z 270
   player.SetAngle X 22
   ```
5. **Observed results:**
   - **Before (`240 FPS`, `g86_standalone_107` / `V#7718`):** Top beam of `TargetHeavy01` (`00000CED`) is empty; the arrow fell `~18.1 u` lower / `~4.85 u` shorter onto the cobblestones below (`rc=0`).
   - **After (`240 FPS`, `g86_standalone_108` / `V#7719`, matching `60 Hz`):** The Iron Arrow impales the dead center of the top wooden beam with the `Iron Arrow` pickup prompt active (`0 px` `60 Hz` diff vs. `R#7717`, `rc=0`), verified on both Level-1 New Game and `weye` saves.

---

## Verification

- `s_phys_arrow_long_drop` (`640x480`, `f05468`):
  - `R#7717` (`Retail 60 Hz`), `V#7720` (`PR #92 60 Hz`, `--shim`), `V#7719` (`PR #92 240 Hz AFTER`, `--shim`): `0 px` ROI diff between `R#7717` and `V#7720`; `274 px` along-shaft sub-step diff (`0.03 px` lateral delta) between `V#7720` and `V#7719`; all three pin the center of the top wooden beam above `y = 272`.
  - `V#7718` (`Base 240 Hz BEFORE`, `--shim`): top beam completely empty (`0` arrow pixels above `y = 272`); dropped onto bridge cobblestones inside the window below `y = 272` (`841 px` diff vs `V#7719`, `989 px` vs `R#7717`).
  - `V#7721` (`Base 240 Hz`, unshimmed `tier0`): confirmed `TargetHeavy01` (`00000CED`) spawns cleanly inside `ICTalosBridge03` (`cell (1,15)`) without interactive console toggles (automated bow release uses `--shim` or interactive input).
  - Interactive unshimmed standalone `Oblivion64.exe` (`Display:iMaxFPS=240`, real `SDL2.dll`, `SendInput`): confirmed `g86_standalone_107` misses under the top beam while `g86_standalone_108` impales the top beam center (`rc=0`).
