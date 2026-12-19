# G-144 evidence: a horse the player walks into turns too far (or too little) above 60 FPS

- **PR:** [`gnarlyman/viblivion#32`](https://github.com/gnarlyman/viblivion/pull/32), head `a47e2b6` (partial fix).
- **Builds:** base = upstream `main` `04cedf5` (build 164); fix = `a47e2b6` (build 236).
- **Domain:** Game Issue (`viblivion` high-FPS parity; original-engine code) / Havok character controller (`bhkCharacterController::ApplyRotationModifier`).
- **Confidence: Medium** (the fix is partial; see section 5).

## 1. `@repro` script and verdict

- Script: [`../repro/g144_push_240.txt`](../repro/g144_push_240.txt) (`@fps 240`); control [`../repro/g144_push_60.txt`](../repro/g144_push_60.txt) (`@fps 60`).
  - Talos Bridge, AI off, fixed movement settings (`ForceAV Speed 40`, `SetGS fMove...`). The player walks west for 1.5 s into the White Horse `0004E28E`, which stands facing north.
  - Side A: contact ahead of the horse's middle. Side B: contact behind it.
- Verdict: `@expect` lines in the script, read from `Repro.log`:
  - `@expect 0004E28E.GetAngle Z - $a0 == 288.5 +- 10` (the 60 FPS turn is -71.5 deg; `GetAngle Z` reads it as 288.5 because it wraps to 0-360).
  - `@expect 0004E28E.GetAngle Z - $b0 == 60.5 +- 4`.
  - Side A's 10 deg tolerance is wide on purpose: the PR restores side A only partly (see section 5).
- Command: `vibqa run-viblivion s_repro_idle_long --build-id <N> --shim --shim-fps <fps> --ini "General:sHarnessConsole=0.5:repro <script>" --ini General:fHarnessQuitAfter=45` (no `--weather-sync`).

| Build | FPS | Run | A turn | B turn | `Repro.log` verdict |
|---|---|---|---|---|---|
| base 164 | 240 | V#11830 | 268.96 (-91.0) | 52.38 | **FAIL (0 passed, 2 failed)** |
| base 164 | 240 | V#11834 | 268.96 (-91.0) | 52.38 | **FAIL (0 passed, 2 failed)** |
| base 164 | 240 | V#11843 | 268.96 (-91.0) | 52.38 | **FAIL (0 passed, 2 failed)** |
| fix 236 | 240 | V#11833 | 280.42 (-79.6) | 62.48 | **PASS (2 passed, 0 failed)** |
| fix 236 | 240 | V#11842 | 280.16 (-79.8) | 62.75 | **PASS (2 passed, 0 failed)** |
| fix 236 | 240 | V#11850 | 280.42 (-79.6) | 62.48 | **PASS (2 passed, 0 failed)** |
| base 164 | 60 (control) | V#11854 | 288.51 (-71.5) | 60.73 | PASS |
| fix 236 | 60 (control) | V#11856 | 288.58 (-71.4) | 60.77 | PASS |

- Base fails 3/3, fix passes 3/3.
- An earlier batch (V#11805-V#11821) used `== -71.5` for side A and failed every build on the angle wrap; its numbers are the same as above (base 268.96 / 52.38, fix 280.16-280.42 / 62.48-62.75, 60 FPS 288.51 / 60.73). The script was corrected and rerun.
- The 60 FPS control differs between builds by 0.07 deg (A) and 0.04 deg (B). The README's earlier runs had identical digits (V#11167 = V#11151); this time they are not. The 15 ms gate means 60 FPS frames take the original line, so this is probably run noise (base repeats at 240 FPS also vary by 0.001 deg), but it was not repeated.

| base 164 @ 240, A after (V#11830) | fix 236 @ 240 (V#11833) | base 164 @ 60 (V#11854) |
|:---:|:---:|:---:|
| ![](repro_base164_240_A_after_v11830.png) | ![](repro_fix236_240_A_after_v11833.png) | ![](repro_base164_60_A_after_v11854.png) |

## 2. Scenario with Retail parity

- Scenario: [`s_g144_horse_push_fps`](../../../../scenarios/scripts/s_g144_horse_push_fps.txt) (`status: confirmed`, 8 shots).
  - Continue (third person), `tgm`, `tai`, `coc ICTalosBridge03`; the horse is enabled, moved to the player and placed at X 6700 facing north. For each side the player is put at X 6797 Y 63424 facing west and holds W for 90 frames (1.5 s). The save's own movement settings are used (no `SetGS`), so the numbers differ from the `@repro`.
  - Console shots after each push read the horse's `GetAngle Z` (`prid 0004E28E` stays selected; Retail's console does not accept `0004E28E.GetAngle Z`).
- Sweeps: `vibqa sweep --build-id 164 --shim --shim-fps 240 --weather-sync --scenarios s_g143_shock_bolt_fps,s_g144_horse_push_fps ...`, then `--build-id 236 --scenarios s_g144_horse_push_fps` (same Retail golden).

| Run | Build / FPS | Headline | Visual | A turn | B turn |
|---|---|---|---|---|---|
| R#11999 | Retail @ 60 | (golden) | | **289.66 (-70.3)** | **61.51** |
| V#12018 | base 164 @ 240 | 72.64% | 53.25% | 272.44 (-87.6) | 53.44 |
| V#12039 | fix 236 @ 240 | 78.23% | 64.43% | 288.8x (-71.2) | 63.84 |

- Against Retail, the base turns side A 17 deg too far and side B 8 deg too little. The fix is within 1 deg on side A and 2.3 deg over on side B.
- The headline score rises 5.6 points and the visual score 11.2 points, from the horse's pose in the after shots.
- The last digit of the fix's A angle is hidden by the console cursor (`288.8`).

| Retail @ 60, A (R#11999, f03206) | base 164 @ 240 (V#12018) | fix 236 @ 240 (V#12039) |
|:---:|:---:|:---:|
| ![](scen_retail60_A_console_f03206_r11999.png) | ![](scen_base164_240_A_console_f03206_v12018.png) | ![](scen_fix236_240_A_console_f03206_v12039.png) |
| ![](scen_retail60_B_console_f04329_r11999.png) | ![](scen_base164_240_B_console_f04329_v12018.png) | ![](scen_fix236_240_B_console_f04329_v12039.png) |

## 3. Root cause (in the code)

`bhkCharacterController::ApplyRotationModifier` (`bhkCharacterController.cpp:1612`) lowers the push turn rate `fRotMod` by 0.05 on every call, which is every frame, instead of by elapsed time. At 240 FPS the rate changes 4 times as fast inside the 0.2 s push window. The fix takes the 0.05 step once per 1/60 s of push time for frames shorter than 15 ms. See [`../README.md`](../README.md).

## 4. Standalone `Oblivion64.exe` steps (no harness)

Option A, the repro script: copy all of [`../repro/g144_push_240.txt`](../repro/g144_push_240.txt), open the console and press `Ctrl+V`. It walks into the horse twice, prints both turns and the PASS/FAIL lines on the HUD and in `Repro.log`, and restores the world. Run [`../repro/g144_push_60.txt`](../repro/g144_push_60.txt) the same way to compare.

Option B, by hand:

1. Load a save, open the console and enter:
   ```text
   SetNumericINISetting "iMaxFPS:Display" 240
   tai
   coc ICTalosBridge03
   ```
2. After the load, switch to third person, open the console and enter:
   ```text
   prid 0004E28E
   enable
   moveto player
   player.SetPos X 6797
   player.SetPos Y 63424
   player.SetPos Z 1024
   player.SetAngle Z 270
   SetPos X 6700
   SetPos Y 63364
   SetPos Z 1024
   SetAngle Z 0
   ```
3. Close the console and hold W for about 1.5 s, walking into the horse's front half. Open the console and enter `GetAngle Z`. **Bug:** at 240 FPS it reads about 272 (the horse swung about 88 deg); at 60 FPS (and in Retail) about 290 (70 deg).

## 5. Confidence and doubts

- **Medium**, because the fix is partial:
  - In the `@repro` (fixed movement settings), side A still turns 8 deg further than at 60 FPS (-79.7 against -71.5); the `@expect` tolerance of 10 deg lets it pass. Side B is 2 deg over (62.5-62.8 against 60.7).
  - In the scenario (the save's own settings) side A matches Retail within 1 deg, and side B is 2.3 deg over.
  - The PR's candidate causes for the leftover (an idle frame per 0.2 s window, and the push distance itself, G-88) were not tested here.
- Other High criteria hold: base fails 3/3 and fix passes 3/3 on `@expect`; Retail was compared; the cause is in the code.
- One scenario run per build.
