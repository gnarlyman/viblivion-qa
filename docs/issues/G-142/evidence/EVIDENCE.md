# G-142 evidence: rain ripples on water fade above 60 FPS

- **PR:** [`gnarlyman/viblivion#29`](https://github.com/gnarlyman/viblivion/pull/29), fix `17caf44`.
- **Builds:** base = upstream `main` `04cedf5` (build 164); fix = build 228, built from `cc3b906`. `git diff 17caf44 cc3b906` changes only the comment above the fix (3 lines added, 5 removed, all `//`), so build 228 has the PR's code.
- **Domain:** Game Issue (`viblivion` high-FPS parity) / Rendering / Water (`WaterShaderDisplacement::Render`).
- **Confidence: Medium.** The `@repro` result is clean, but the Retail scenario does **not** show the fix working. See section 5.

## 1. `@repro` script and verdict

- Script: [`../repro/g142_hover_240.txt`](../repro/g142_hover_240.txt) (`@fps 240`); control [`../repro/g142_hover_60.txt`](../repro/g142_hover_60.txt) (`@fps 60`).
  - `player.PositionWorld 4300 63424 1024 4.7124 Tamriel` (Talos Bridge), rain `fw 00038EF2 1`, `tcl`, hover at X 4900 Y 64800 Z 120 looking down (pitch 55), four screenshots after about 9.5 s of rain.
- Verdict: [`../repro/g142_metric.py`](../repro/g142_metric.py). Ripples cannot be read through a console function, so the verdict is a metric over the screenshots.
  - Ripple contrast = mean absolute 4-neighbour Laplacian of luma over the water band above the hands (top 200 of 480 rows), averaged over `hover_0..3`. Rain rings add fine contrast.
  - **PASS if ripple >= 2.4.**
- Command: `vibqa run-viblivion s_repro_idle_long --build-id <N> --shim --shim-fps <fps> --ini "General:sHarnessConsole=0.5:repro <script>" --ini General:fHarnessQuitAfter=45` (no `--weather-sync`).

| Build | FPS | Run | Ripple | Verdict |
|---|---|---|---|---|
| base 164 | 240 | V#11735 | 1.893 | **FAIL** |
| base 164 | 240 | V#11742 | 1.881 | **FAIL** |
| base 164 | 240 | V#11747 | 1.941 | **FAIL** |
| fix 228 | 240 | V#11737 | 2.820 | **PASS** |
| fix 228 | 240 | V#11746 | 2.654 | **PASS** |
| fix 228 | 240 | V#11748 | 2.829 | **PASS** |
| base 164 | 60 (control) | V#11753 | 2.848 | PASS |
| fix 228 | 60 (control) | V#11756 | 2.848 | PASS (same per-shot values as base) |

- Base fails 3/3, fix passes 3/3. The rain is random, so repeats differ a little; the gap (1.94 against 2.65) is wide.
- The same script without the `@fps 240` line (shim clock only): fix V#11981 3.004 PASS, base V#11982 1.878 FAIL.
- Variants closer to the scenario, all on fix 228 at `@fps 240`: `coc ICTalosBridge03` + `tgm` V#12029 2.414 (PASS, just), `coc` without `tgm` V#12030 2.733, `PositionWorld` + `tgm` V#12032 3.098 (scripts `E:\ViblivionQA\scratch\evid5\g142_v1.txt`..`v3.txt`, local).

| base 164 @ 240 (V#11735) | fix 228 @ 240 (V#11737) | base 164 @ 60 (V#11753) |
|:---:|:---:|:---:|
| ![](repro_base164_240_hover1_v11735.png) | ![](repro_fix228_240_hover1_v11737.png) | ![](repro_base164_60_hover1_v11753.png) |

## 2. Scenario with Retail parity

- Scenario: [`s_g142_rain_ripples_fps`](../../../../scenarios/scripts/s_g142_rain_ripples_fps.txt) (`status: confirmed`, 11 shots).
  - Continue (first person), `tgm`, `tai`, `coc ICTalosBridge03`; console: `fw 00038EF2 1` (rain), `set gamehour to 13`, `tcl`, `player.SetPos X 4900`, `Y 64800`, `Z 120`, `SetAngle Z 270`, `SetAngle X 55`; rain re-applied 1.5 s later; six `hover` shots after 5 s of rain (f03045-f03120) and four `late` shots 5 s after that (f03345-f03390). No console is open in front of the shots.
- Sweeps: `vibqa sweep --build-id 164 --shim --shim-fps 240 --weather-sync --scenarios s_g142_rain_ripples_fps --parallel-viblivion 2 --parallel-retail 1`, then `--build-id 228` (same Retail golden). Metric: `g142_metric.py --glob` over the harness shots.

| Run | Build / FPS | Headline | Visual | Ripple, hover (5 s) | Ripple, late (10 s) |
|---|---|---|---|---|---|
| R#12043 | Retail @ 60 | (golden) | | **2.67** (2.57-2.91) | **2.72** |
| V#12049 | base 164 @ 240 | 92.33% | 91.85% | **1.87** | 1.82 |
| V#12061 | fix 228 @ 240 | 92.42% | 92.03% | **1.68** | 1.74 |

- **The fix does not bring the ripples back in the scenario.** Retail and 60 FPS have dense rings; base and fix at 240 FPS both show sparse, large rings.
- Same with the first version of the scenario (a console block 20 frames before the shots): base V#11900 1.80, fix V#11941 1.76 (with `--weather-sync`), fix V#12014 1.81 (without), fix at `--shim-fps 60` V#11987 3.00; Retail R#11869 2.68.
- The headline and visual scores barely move, as the rings are fine detail.

| Retail @ 60 (R#12043, f03360) | base 164 @ 240 (V#12049) | fix 228 @ 240 (V#12061) |
|:---:|:---:|:---:|
| ![](scen_retail60_f03360_r12043.png) | ![](scen_base164_240_f03360_v12049.png) | ![](scen_fix228_240_f03360_v12061.png) |

## 3. Root cause (in the code; incomplete)

`WaterShaderDisplacement::Render` (`src/BSShader/WaterShaderDisplacement.cpp`, about lines 476-480) adds the frame time to the shared `afTime[3]` and `afUpdateTimer[1]` on every call; the rain and wading passes share them, and the drop count `(int)(iNumRipplesPerSecond * afTime[3])` drops its fraction. The fix feeds both timers in whole 1/60 s ticks from a per-pass static accumulator for frames shorter than 15 ms.

**Unverified hypothesis for the scenario result:** the accumulator adds `fDelta` once per `Render` call, not once per frame. If several water geometries are drawn per frame (more of them after `coc ICTalosBridge03` than after `PositionWorld`), a 1/60 s tick fires on most frames at 240 FPS, which is the bug again. This would also explain why the `coc` variant of the repro scored lowest (2.41). A diagnostic build counting `Render` calls per frame in both setups would settle it.

## 4. Standalone `Oblivion64.exe` steps (no harness)

Option A, the repro script: copy all of [`../repro/g142_hover_240.txt`](../repro/g142_hover_240.txt), open the console and press `Ctrl+V`. It hovers over the river in rain at a fixed 240 FPS, saves `Repro_hover_*.png` beside the game and restores the world. Compare with [`../repro/g142_hover_60.txt`](../repro/g142_hover_60.txt).

Option B, by hand:

1. Load a save, open the console and enter:
   ```text
   SetNumericINISetting "iMaxFPS:Display" 240
   player.PositionWorld 4300 63424 1024 4.7124 Tamriel
   ```
2. After the load, switch to first person, open the console and enter:
   ```text
   fw 00038EF2 1
   set gamehour to 13
   tcl
   player.SetPos X 4900
   player.SetPos Y 64800
   player.SetPos Z 120
   player.SetAngle Z 270
   player.SetAngle X 55
   ```
3. Close the console and look at the river for 10 s. **Bug:** the water is nearly smooth, with a few large rings. At `iMaxFPS` 60 it is covered in small rain rings. Enter `tcl` again afterwards.

## 5. Confidence and doubts

- **Medium:**
  - For: base fails 3/3 and fix passes 3/3 on the `@repro` with a clear margin; 60 FPS is unchanged.
  - Against: in the Retail scenario the fix at 240 FPS stays at the base level (1.68-1.81 against Retail 2.67-2.72), in two scenario versions and with and without `--weather-sync`. The repro and the scenario differ only in how the player gets there (`PositionWorld` against `coc` and typed console commands); the cause is not proven (hypothesis in section 3).
- **Recommendation:** treat the PR as not verified against Retail until the scenario passes; check the per-call accumulation first.
- The metric is sensitive to the camera and the weather's random drops; it works for these fixed views only.

## 6. Follow-up: second commit `8106004` (build 274) and the remaining gap (G-150)

- **Diagnostic build 273 (`8ec09de`, local):** `fDelta` is always the frame time (0.0042 at 240 FPS).
  - `Render` runs twice a frame after a `PositionWorld` teleport: rain once, wading once.
  - It runs 3 times a frame after `coc ICTalosBridge03`: rain once, wading twice. The second wading call is a second wading actor.
  - The per-pass accumulator of `17caf44` therefore advanced the wading pass by 50.8 s of ticks in 25.7 s of real time.
- **`8106004`:** decides once per frame (`Main::iFrameCounter`) whether a tick is due. In a tick frame every call adds one tick; otherwise nothing is added.

| Case | Runs | Ripple |
|---|---|---|
| Repro 240, build 274 | V#12127, V#12129, V#12130, V#12131 | 2.985, 2.941, 2.629, 2.911: PASS 4/4 |
| Repro 60, 274 / 228 / base 164 | V#12132, V#12137 / V#12133 / V#12134–V#12136 | 2.911, 2.917 / 2.911 / 3.118, 2.919, 2.857 |
| Scenario 240, build 274 | V#12138, V#12141 | 2.34, 2.34 (Retail 2.67, base 1.87, v1 1.68) |
| Scenario 60, 274 / base 164 | V#12140 / V#12149 | 2.89 / 2.90 |

**Remaining gap: G-150.**
- The second wading entry belongs to the spawned actor `ff000801`.
- At 240 FPS it rests at z −5.0 (not deep), so its entry never retires.
- At 60 FPS it rests at z −11.2 (deep), so its entry retires after 10 s.
- The extra wading pass shares `afUpdateTimer` with the rain pass: rain steps are 31.8/s at 240 FPS against 9.3/s at 60 FPS.
- Logs are in `E:\ViblivionQA\scratch\g142v2\` (`wade_*.txt`, `actor_*.txt`, `steps_*.txt`).

**Confidence: Medium.** The timer fix is proven by the repro and by the 60 FPS control. The scenario gap is explained by G-150.
