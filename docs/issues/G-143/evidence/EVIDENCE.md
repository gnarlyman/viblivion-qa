# G-143 evidence: the shock bolt's tail retracts too fast above 60 FPS

- **PR:** [`gnarlyman/viblivion#31`](https://github.com/gnarlyman/viblivion/pull/31), fix `9c6b237`.
- **Builds:** base = upstream `main` `04cedf5` (build 164); fix = `9c6b237` (build 234).
- **Domain:** Game Issue (`viblivion` high-FPS parity; original-engine code) / Rendering / Magic (`BoltShaderProperty::UpdateBolt`).
- **Confidence: High.** Reasons below.

## 1. `@repro` script and verdict

- Script: [`../repro/g143_bolt_240.txt`](../repro/g143_bolt_240.txt) (`@fps 240`); control [`../repro/g143_bolt_60.txt`](../repro/g143_bolt_60.txt) (`@fps 60`, frame waits scaled so the shots fall at the same game times).
  - Talos Bridge at night, clear weather, AI off. An XMarker 300 u ahead casts Low-Damage Shock (`0004EFDE`) at a bandit about 820 u further. A screenshot every 50 ms of game time for 1.2 s.
- Verdict: [`../repro/g143_metric.py`](../repro/g143_metric.py). The bolt cannot be read through a console function, so the verdict is a metric over the screenshots.
  - Bolt pixels: luma at least 60 above the pre-cast frame, blue >= 180, blue - red >= 30, rows 150-319.
  - Bolt time = the last shot of the first continuous run with >= 200 bolt pixels (the hit glow on the target from about 1050 ms is not the bolt).
  - **PASS if the bolt time is >= 700 ms.**
- Command: `vibqa run-viblivion s_repro_idle_long --build-id <N> --shim --shim-fps <fps> --ini "General:sHarnessConsole=0.5:repro <script>" --ini General:fHarnessQuitAfter=45` (no `--weather-sync`).

| Build | FPS | Run | Bolt time | Verdict |
|---|---|---|---|---|
| base 164 | 240 | V#11759 | 500 ms | **FAIL** |
| base 164 | 240 | V#11763 | 500 ms | **FAIL** |
| base 164 | 240 | V#11771 | 500 ms | **FAIL** |
| fix 234 | 240 | V#11762 | 800 ms | **PASS** |
| fix 234 | 240 | V#11769 | 750 ms | **PASS** |
| fix 234 | 240 | V#11774 | 750 ms | **PASS** |
| base 164 | 60 (control) | V#11779 | 750 ms | PASS |
| fix 234 | 60 (control) | V#11782 | 750 ms | PASS |

- Base fails 3/3, fix passes 3/3, with a 250 ms gap between the worst fix run and the best base run.
- At 60 FPS both builds give 750 ms (the fix's 15 ms gate leaves 60 FPS frames on the original path).
- The pixel counts of repeated runs differ slightly (V#11762 against V#11769), so the bolt drawing is not bit-identical run to run; the verdicts are.
- The comment lines of both scripts were reworded while the queue ran (V#11769 onward read the new comments). The command lines did not change.

| base 164 @ 240, 650 ms (V#11759) | fix 234 @ 240, 650 ms (V#11762) | base 164 @ 60, 650 ms (V#11779) |
|:---:|:---:|:---:|
| ![](repro_base164_240_650ms_v11759.png) | ![](repro_fix234_240_650ms_v11762.png) | ![](repro_base164_60_650ms_v11779.png) |

## 2. Scenario with Retail parity

- Scenario: [`s_g143_shock_bolt_fps`](../../../../scenarios/scripts/s_g143_shock_bolt_fps.txt) (`status: confirmed`, 27 shots).
  - Continue (third person), night (`set gamehour to 23`), `tgm`, `tai`, `coc ICTalosBridge03`. Player at X 4300 Y 63424 facing east; the White Horse `0004E28E` at X 5350 Y 63254 as the target.
  - `player.PlaceAtMe 0000003B 1 300 0` places an XMarker, which is `FF0008FD` on both engines (the console shot `console_marker` shows `GetPos: X >> 4600.00` after `prid FF0008FD` / `SetPos X 4600`). The marker casts `0004EFDE` at the horse.
  - Actors' scripted casts (`player.cast`, the horse's `cast`) drew no bolt in a test (V#11927, V#11936), which is why a marker casts.
  - Shots every 3 frames (50 ms) for 1.2 s after the console closes.
- Sweeps: `vibqa sweep --build-id 164 --shim --shim-fps 240 --weather-sync --scenarios s_g143_shock_bolt_fps,s_g144_horse_push_fps --parallel-viblivion 2 --parallel-retail 1`, then `--build-id 234 --scenarios s_g143_shock_bolt_fps` (same Retail golden).
- Metric: the bolt pixel rule above, against the last shot (1.2 s, bolt gone; the pre-cast shot is taken while the third-person camera still settles), with the horse's box (rows 215-289, columns 350-399) removed because its hit glow is also bright blue. Local helper: `E:\ViblivionQA\scratch\evid5\scen_bolt.py`.

| Run | Build / FPS | Headline | Visual | Bolt time | Bolt pixels at 450 / 550 / 650 ms |
|---|---|---|---|---|---|
| R#12007 | Retail @ 60 | (golden) | | **600 ms** | 2077 / 625 / 147 |
| V#12019 | base 164 @ 240 | 94.27% | 95.56% | **450 ms** | 654 / 0 / 0 |
| V#12037 | fix 234 @ 240 | 94.25% | 95.52% | **650 ms** | 3066 / 1164 / 265 |

- Retail keeps the bolt until 600 ms; the base loses it after 450 ms; the fix keeps it until 650 ms, within one shot of Retail.
- The headline and visual scores do not separate the builds: the bolt is on screen for a few of the 27 shots and covers a small area.

| Retail @ 60, 550 ms (R#12007, f03431) | base 164 @ 240 (V#12019) | fix 234 @ 240 (V#12037) |
|:---:|:---:|:---:|
| ![](scen_retail60_550ms_f03431_r12007.png) | ![](scen_base164_240_550ms_f03431_v12019.png) | ![](scen_fix234_240_550ms_f03431_v12037.png) |

## 3. Root cause (in the code)

`BoltShaderProperty::UpdateBolt` (`src/BSShader/BoltShaderProperty.cpp:27-31`; Retail PC 1.2.1 `0x007F3530` does the same) removes `max(1, (int)(dt * added / elapsed))` tail segments per frame. A shock bolt adds about 62 segments per second, so above 62 FPS the count truncates to 1 and the tail retracts 1 segment per frame: 240 segments per second at 240 FPS. The fix removes segments in whole 1/60 s steps for frames shorter than 15 ms, carrying the rest in `fCleanupTime`. See [`../README.md`](../README.md).

## 4. Standalone `Oblivion64.exe` steps (no harness)

Option A (recommended), the repro script: copy all of [`../repro/g143_bolt_240.txt`](../repro/g143_bolt_240.txt), open the console and press `Ctrl+V`. It runs at a fixed 240 FPS, saves `Repro_s*_*ms.png` beside the game and restores the world. Repeat with [`../repro/g143_bolt_60.txt`](../repro/g143_bolt_60.txt) to compare.

Option B, by hand (the marker's reference ID is the first one placed in the session; `FF0008FD` in a fresh load of the QA save, check with `GetPos X` after `prid`):

1. Load a save, open the console and enter:
   ```text
   SetNumericINISetting "iMaxFPS:Display" 240
   set gamehour to 23
   tai
   coc ICTalosBridge03
   ```
2. After the load, switch to third person, open the console and enter:
   ```text
   player.SetPos X 4300
   player.SetPos Y 63424
   player.SetPos Z 1024
   player.SetAngle Z 90
   prid 0004E28E
   enable
   moveto player
   SetPos X 5350
   SetPos Y 63254
   SetPos Z 1024
   player.PlaceAtMe 0000003B 1 300 0
   prid FF0008FD
   SetPos X 4600
   SetPos Y 63594
   SetPos Z 1114
   cast 0004EFDE 0004E28E
   ```
3. Close the console at once and watch. **Bug:** the lightning is gone after about 0.45 s. With `iMaxFPS` 60 (or the fix) it shrinks away over about 0.6-0.75 s.

## 5. Confidence and doubts

- **High:** base fails 3/3 and fix passes 3/3 on the same script; the metric has a clear margin (500 ms against 750-800 ms, threshold 700 ms); Retail was compared and the fix matches it to one 50 ms shot (650 against 600 ms, base 450 ms); the cause is shown in the code and matches Retail's function.
- **Doubts:**
  - The fix runs a little longer than Retail in the scenario (650 against 600 ms). The shot grid is 50 ms, and Retail and the shim do not start the cast on the same sub-frame, so one shot of difference is within the measurement.
  - One scenario run per build.
  - The by-hand steps rely on the placed marker's ID; the repro script does not.
