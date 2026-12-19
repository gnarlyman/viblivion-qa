# G-89: High-FPS Physics (`bhkCharacterController`, Audit A-5) — Stillness Deadzone Freezes Creep up to `2.4 u/s` at 240 FPS

- **Status:** **RESOLVED PENDING #115 MERGE — see 2026-12-15 entry below**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-89` (Static Audit `A-5`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Character Stillness Gate (Tier A) |
| **Status** | **RESOLVED PENDING #115 MERGE — see 2026-12-15 entry below** |
| **Evidence Level** | **Direct 240 Hz Before -> After Runtime Quantitative & Visual Proof** (`s_phys_slow_creep_stillness`: Base `#107` `V#7543` stalls at `dX = -4.99 u` over 18.4 s (`156,389 px` vs Retail `R#7522`) -> PR #92 `#108` `V#7547` restores `-33.98 u` matching 60 Hz `V#7544` `-33.33 u` & Retail) |
| **Source Location** | `src/BSHavok/bhkCharacterController.cpp:2713-2722` |
| **Guarding Scenarios** | `s_phys_slow_creep_stillness`, `s_walk`, `s_g54_warehouse_moveto_probe`, `s_unlocked_fps_240hz_simulation_parity` |

## What the Player Sees

Light analog-stick tilt or heavy over-encumbrance creeping between `0.6 u/s` and `2.4 u/s` freezes the character completely in place at 240 FPS (`4.8 u/s` at 480 FPS).

## Root Cause & Surgical Fix

- **Root Cause:** `CloseTo(Displacement, NiPoint3::ZERO, 0.0099999998f)` tested per-frame displacement `v * dt < 0.01 u` against an unscaled 60 Hz distance constant (`0.01 u / (1/60s) = 0.6 u/s`).
- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `f9696bb`):** Scale the `0.0099999998f` tolerance by `pParams->fTime / fRefStep` when `pParams->fTime > 0.0f && fRefStep - pParams->fTime > 1e-3f`, preserving the exact `0.6 u/s` velocity threshold at all high framerates.

## Standalone `Oblivion64.exe` Reproduction Steps

Verified on unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60`) from both Level-1 New Game (even with Fortify Speed/Athletics buffs) and `weye` saves (`zero ~16 s manual walk or save-stat guesswork`):

- **(a) Warp onto dry Talos Bridge in 3rd-person, normalize to `1.5 u/s` creep, & measure `3 s` walk:** Switch to **3rd-person view (`R` if in 1st-person)**. Open `` ` `` and paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if your save started outdoors`), then paste Block 2 (`aims down onto cobblestones, prints X = 6500.00, holds W hands-free`), watch `~3 s`, then paste Block 3:
- **(b) Console commands (`Ctrl+V`):**
  ```text
  stopquest Tutorials
  stopquest MQ01
  tgm
  player.PositionWorld 6500 63424 1030 4.7124 Tamriel
  fw 00038EEE 1
  set gamehour to 12
  ```
  Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, and paste:
  ```text
  player.SetPos X 6500
  player.SetPos Y 63424
  player.SetAngle Z 270
  player.SetAngle X 55
  player.ForceAV Speed 40
  player.ForceAV Athletics 0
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
  Close `` ` `` and watch your character's feet against the cobblestone seams for **`~3 s` hands-free**, then reopen `` ` `` and paste:
  ```text
  ReleaseKey 17
  player.GetPos X
  ```
  *(Or tilt an XInput analog thumbstick slightly at `~1–2 u/s`.)*
- **(c) Observed results:**
  - **Before (`240 FPS`):** Character feet are **dead-frozen** on the cobblestones (`X: 6500.00 -> 6499.91–6500.00` over `3 s`; `dX = -4.99 u` over `18.4 s` in `s_phys_slow_creep_stillness`) until speed exceeds `2.4 u/s`.
  - **After (`240 FPS`, matching `60 FPS`):** Creeps forward smoothly across the cobblestone mortar lines right away (`X: 6500.00 -> 6494.62` at `240 Hz` vs. `6494.52` at `60 Hz` over `3 s`; `dX = -33.98 u` over `18.4 s` in `V#7547`).

## Verification & Visual Evidence (`Base #107` -> `PR #92 #108`)

- `s_phys_slow_creep_stillness` (`1.5–1.8 u/s` forward walk on Talos Bridge, `f03640`):
  - **60 Hz (`#107` `V#7542` & PR #92 `#108` `V#7544`):** `X: 6469.74 -> 6436.41` (**`dX = -33.33 u`**).
  - **Base 240 Hz (`#107` `V#7543`, BEFORE):** `X: 6468.96 -> 6463.97` (**`dX = -4.99 u`**, 85% frozen; **`156,389 px`** diff vs Retail `R#7522`).
  - **PR #92 240 Hz (`#108` `V#7547`, AFTER):** `X: 6468.95 -> 6434.97` (**`dX = -33.98 u`**, restoring full creep speed; Retail diff drops to `48,253 px`, **`155,594 px`** improvement vs BEFORE).

![Bug G-89 Slow Creep Stillness Triptych](triptych_slow_creep_240hz.png)
![Bug G-89 Slow Creep Stillness Blink GIF](blink_slow_creep_240hz.gif)

## 2026-12-15: tested against new-coke/viblivion#115

- `#92` and `#99`, which carried the earlier fix, were closed without merge on 2026-12-15. [#115](https://github.com/new-coke/viblivion/pull/115) (fixed-60 Hz simulation) replaces them.
- Builds: `163` = `main` `04cedf5` + `#115` `f896df4`; control `164` = `main` `04cedf5`. `s_repro_idle_long`, `--shim` at the script's FPS.
- **Result:** **FIXED BY [#115](https://github.com/new-coke/viblivion/pull/115) `f896df4`** — moves `4.906 u` at 240 = 60 (`main` 240 `0.0005 u`). Reopens if #115 is not merged.
- **Runs:** [`6_g89.txt`](../../repro/pr92/6_g89.txt): main V#9618 FAIL / 60 V#9660; #115 V#9619 PASS / 60 V#9661
- **Second runs:** Repeats, identical: #115 V#9730, main V#9731. No verdict changed.
- **Re-verify on merge:** rerun on the merged `main` when `#115` merges or its head changes.
