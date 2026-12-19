# Bug G-86 — Long-Range High-Arc Arrow Drop (`bhkCharacterStateProjectile` Frame-1 Gravity & Drag)

## Issue Classification

- **Category:** Game Issue (`new-coke/viblivion`)
- **Sub-Category:** High-FPS Physics / Havok Projectile Step (`bhkCharacterController` / `bhkCharacterStateProjectile`)
- **Status:** **RESOLVED PENDING #115 MERGE — see 2026-12-15 entry below**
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

Verified on standalone unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60` in `Oblivion.ini`) from both Level-1 New Game and `weye` saves (`streamlined 2-paste setup + 1-paste inspect; 2+`-line pastes auto-execute on `Ctrl+V` when PR `#102` is present):

- **(a) Equip bow (`tgm` OFF), place target at `X = 4300`, aim `-75.0°` from `X = 11649`, & fire full-draw shot:** Ensure 1st-person view (`R` if in 3rd-person) and `tgm` OFF. Open `` ` ``, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if your save started outdoors`), then paste Block 2 (`anchors static TargetHeavy01 00000CED at 4300 and aims West -75.0° from 11649`), draw/fire full shot, wait `~20.5 s` for impact, then paste Block 3 to inspect the target beam:
- **(b) Console commands (`Ctrl+V`) & action:**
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
  player.PositionWorld 4300 63424 1024 4.7124 Tamriel
  fw 00038EEE 1
  set gamehour to 12
  ```
  Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, and paste:
  ```text
  player.SetPos X 4300
  player.SetPos Y 63424
  player.SetPos Z 1024
  player.SetAngle Z 0
  player.SetAngle X 0
  player.placeatme 00000CED 1 0 0
  player.SetPos X 11649
  player.SetPos Y 63424
  player.SetPos Z 1024
  player.SetAngle Z 270
  player.SetAngle X -75.0
  ```
  Close `` ` `` and wait `~1.5 s` for `"Loading area..."`. Make sure the Steel Bow is raised in hand (press `F` once ONLY if sheathed), hold **Left Mouse Button for `>= 2.5 s`** (full draw) without moving the mouse, release, wait `~20.5 s` for impact, then reopen `` ` `` and paste:
  ```text
  player.SetPos X 4354
  player.SetPos Y 63424
  player.SetPos Z 1024
  player.SetAngle Z 270
  player.SetAngle X 22
  ```
- **(c) Observed results:**
  - **Before (`240 FPS`, `Base #107` / `V#7718`):** Arrow loses `~18.1 u` vertical drop / `~4.85 u` horizontal reach, dropping short below the underside of `TargetHeavy01` (`00000CED`)'s top beam (`steel arrowhead dangling in empty air beneath the upper beam`).
  - **After (`240 FPS`, `PR #92 #108` / `V#7719`, matching `60 Hz`):** Arrow impales cleanly dead-center into the upper face of the top wooden beam (`Iron Arrow` prompt active; `0 px` `60 Hz` diff vs. `R#7717` in `s_phys_arrow_long_drop` at `X = 11588`).

---

## Verification

- `s_phys_arrow_long_drop` (`640x480`, `f05468`):
  - `R#7717` (`Retail 60 Hz`), `V#7720` (`PR #92 60 Hz`, `--shim`), `V#7719` (`PR #92 240 Hz AFTER`, `--shim`): `0 px` ROI diff between `R#7717` and `V#7720`; `274 px` along-shaft sub-step diff (`0.03 px` lateral delta) between `V#7720` and `V#7719`; all three pin the center of the top wooden beam above `y = 272`.
  - `V#7718` (`Base 240 Hz BEFORE`, `--shim`): top beam completely empty (`0` arrow pixels above `y = 272`); dropped onto bridge cobblestones inside the window below `y = 272` (`841 px` diff vs `V#7719`, `989 px` vs `R#7717`).
  - `V#7721` (`Base 240 Hz`, unshimmed `tier0`): confirmed `TargetHeavy01` (`00000CED`) spawns cleanly inside `ICTalosBridge03` (`cell (1,15)`) without interactive console toggles (automated bow release uses `--shim` or interactive input).
  - Interactive unshimmed standalone `Oblivion64.exe` (`Display:iMaxFPS=240`, real `SDL2.dll`, `SendInput`): confirmed `g86_standalone_107` misses under the top beam while `g86_standalone_108` impales the top beam center (`rc=0`).

## 2026-12-15: tested against new-coke/viblivion#115

- `#92` and `#99`, which carried the earlier fix, were closed without merge on 2026-12-15. [#115](https://github.com/new-coke/viblivion/pull/115) (fixed-60 Hz simulation) replaces them.
- Builds: `163` = `main` `04cedf5` + `#115` `f896df4`; control `164` = `main` `04cedf5`. `s_repro_idle_long`, `--shim` at the script's FPS.
- **Result:** **FIXED BY [#115](https://github.com/new-coke/viblivion/pull/115) `f896df4`** — 240 FPS arrow frame matches 60 FPS (26 px differ; `main` 240 vs 60: ~2,500 px); `main` 60 and #115 60 are pixel-identical; repeat runs identical. The README's "arrow in the top of the beam" picture is not reproduced on either build, so the visual criterion is stale. Reopens if #115 is not merged.
- **Runs:** [`7_g86.txt`](../../repro/pr92/7_g86.txt): main V#9620/V#9690 (240), V#9662 (60); #115 V#9622/V#9691 (240), V#9666 (60)
- **Re-verify on merge:** rerun on the merged `main` when `#115` merges or its head changes.
