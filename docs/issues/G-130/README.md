# G-130 — Tree sway in the storm canopy fixture follows a different path at 120 FPS than at 60 FPS on #16

**Status:** ~~Non-Issue~~ (harness / fixture artifact). Closed 2026-12-16. No game defect and no PR.

**Domain:** Non-Issue. The wind code works the same at every frame rate. The sway path depends on the weather picked at random before the fixture's first console command, and that pick changes with frame rate, build and run. Side finding: see [Rain moves at 60 Hz on #115](#side-finding-rain-moves-at-60-hz-on-115).

## Verdict
- **The wind clock advances at the same rate at 60, 120 and 240 FPS on both `main` and #115.** Over the capture window, traced on instrumented builds, it moves 0.4923–0.4924 on every build and frame rate.
- **The phase at the start of the capture differs because the history differs.** The SpeedTree wind phase keeps `P = ∫ W dt` (W = sky wind speed). This is vanilla `BSTreeManager::UpdateWindMatrices`, unchanged by #113 and #115. When the wind speed changes, the phase is rescaled so that `P` carries over.
- The save loads into a **randomly picked weather** (`Sky::UpdateWeather` → `TESClimate::GetRandomWeather`). The fixture plays in that weather for about 6.3 s, until the first console opens. The pins `fw 00038EEE 1` and the storm are only applied inside that console. So `P` at capture = W(random weather) × 6.3 s + the storm part.
- The random pick depends on how many random numbers the game drew before it, so it changes with frame rate, build and even run. **`main` itself picks a different weather at 240 FPS**, and its sway path then differs from its 60 FPS path in the same way.
- **The "faster" sway is a different sway phase, not faster wind.** Every image path falls into one of three shapes. Each shape matches one traced pre-storm wind speed, whatever the build or frame rate.

## Root cause in numbers (instrumented builds)
The diagnostic builds add per-frame `fprintf` traces in `BSTreeManager::Update` and `Sky::Update`. They were built only in temporary worktrees, which are now removed, and were never committed. `main` = `04cedf5`, #115 = `f896df4`. The canopy fixture uses the standard timeline R#321.

| Build | FPS | Run | Pre-storm W | P at 39.75 s | P gain over capture |
|---|---|---|---|---|---|
| `main` | 60 | V#420 | 0.0980 | 0.759 | 0.4924 |
| `main` | 120 | V#419 | 0.0980 | 0.778 | 0.4924 |
| `main` | 240 | V#421 | **0.1451** | **1.080** | 0.4924 |
| #115 | 60 | V#417 | 0.0980 | 0.763 | 0.4923 |
| #115 | 120 | V#418 | **0.1451** | **1.073** | 0.4923 |
| #115 | 240 | V#416 | **0.0745** | **0.636** | 0.4924 |

- ΔP between the 0.1451 and 0.0980 groups is 0.31, which is (0.1451 − 0.0980) × 6.6 s of world time before the console.
- Only the sky's current-weather pointer and its wind speed differ. The transition percentage is 1.0 everywhere, and no transition is running.
- See [`wind_clock_main_vs_pr115.png`](wind_clock_main_vs_pr115.png). The lines lie on top of each other in groups: `main` 60/120 with #115 60, and `main` 240 with #115 120.

## Motion lab matrix (2 runs per cell)
Scratch home `E:\ViblivionQA\scratch\g124_motion_20261215`, timeline R#321, shim `c48f1ca9…` (the 2026-12-14 build, copied unchanged), headless Vulkan, uncapped draw, `s_motion_fp_tree_storm_canopy_6`. Scratch builds: 13 = 164 `main 04cedf5`, 11 = 163 #115 alone (`a48b958` = `04cedf5` + `f896df4`), 12 = 165 #113 alone (`45bbd7e`), 10 = 175 #16 head (`10386f2`).

- **Path shape** is the canopy's phase-correlation range (x × y px) over the 1.6 s capture. The three shapes are A ≈ 0.9 × 0.6, B ≈ 2.5–3.0 × 4.0–5.2 and C ≈ 4.8 × 1.9.
- **RMS** is the distance of that path from the same build's 60 FPS run (V#38x r1).
- **Rain held** is the fraction of frame steps in which the static tower region did not change at all.

| Build | FPS | Runs | Path shape | RMS vs own 60 (px) | Rain held |
|---|---|---|---|---|---|
| `main` (13) | 60 | V#380, V#392 | A, A | —, 0.06 | 0, 0 |
| `main` (13) | 120 | V#384, V#396 | A, A | 0.11 | 0, 0 |
| `main` (13) | 240 | V#388, V#400 | **B, B** | **1.53** | 0, 0 |
| #115 (11) | 60 | V#381, V#393 | A, A | —, 0.09 | 0, 0 |
| #115 (11) | 120 | V#385, V#397 | **B, B** | **1.41** | **0.50, 0.50** |
| #115 (11) | 240 | V#389, V#401 | **C, C** | **1.99** | **0.75, 0.75** |
| #113 (12) | 60 | V#382, V#394 | C, C | —, 0.08 | 0, 0 |
| #113 (12) | 120 | V#386, V#398 | C, C | 0.10–0.11 | 0, 0 |
| #113 (12) | 240 | V#390, V#402 | **B, B** | **2.26–2.32** | 0, 0 |
| #16 (10) | 60 | V#383, V#395 | A, A | —, 0.01 | 0, 0 |
| #16 (10) | 120 | V#387, V#399 | **B, B** | **1.30** | **0.50, 0.50** |
| #16 (10) | 240 | V#391, V#403 | **C, C** | **2.00** | **0.75, 0.75** |

- The camera is still in every run: the static tower moves at most 0.15 px.
- Each shape matches one traced wind speed: A = 0.0980, B = 0.1451, C = 0.0745 (on #115 at 240). A build whose 60 and 120 FPS runs pick the same weather (`main`, #113) matches itself. A build whose pick differs (#115, #16) does not.
- The pick also differs between runs of the same build and FPS. In the earlier check, V#359 (`main` 151 at 60, shape C) and V#371 (shape A) differ by 2.0 px RMS. That earlier check found `main` matching itself at 120 only because both of its rates happened to pick the same weather.
- **The canopy "speed" from the earlier check (5.6 vs 2.2 px/s) is not a wind rate.** It follows the shape too: shape B runs read 31–47 px/s path length, `main` at 240 included, because the phase-correlation path is noisy in that sway phase.

## Side finding: rain moves at 60 Hz on #115
- On #115 and #16, rain (and the rest of `Sky::Update`: clouds, sun, moons and precipitation) advances only on frames that run a 60 Hz simulation step. It is driven from `TES::UpdateCellAnimations` inside the fixed tick.
- At 120 FPS the rain image is identical on every second frame. At 240 FPS it is identical on 3 of 4 frames. `main` and #113 move it on every frame.
- See [`rain_steps_120_240.png`](rain_steps_120_240.png): consecutive-frame differences ×8. On #115 and #16, the frames without a simulation step show only the canopy, which moves every frame, and the tower reads 0.00.
- #115's description lists wind, water, faders and LOD as advancing on every display frame, but not precipitation.
- **This is a candidate for its own tracker row (high-FPS smoothness on #115).** Visual impact is untested. It is outside G-130's scope and was not fixed here.

## Command lines
```powershell
$env:VIBQA_HOME='E:\ViblivionQA\scratch\g124_motion_20261215'; $env:MOTION_TIMELINE='321'
$env:VIBQA_SHIM_DLL='<copy of tools\vib_shim\out\vib_sdl2_shim.dll, sha c48f1ca9…>'
# one game per sweep, 4 at a time; builds 13, 11, 12, 10; FPS 60, 120, 240; 2 reps
.\.venv\Scripts\python.exe tools/motion_lab/capture.py --config $env:VIBQA_HOME\probe\config.toml sweep --build-id <b> --shim --shim-fps <fps> --weather-sync --scenarios s_motion_fp_tree_storm_canopy_6 --parallel-viblivion 1 --parallel-retail 1 --report-out $env:VIBQA_HOME\m_g130_b<b>_<fps>_r<n>.json
# diagnostic builds 14 (#115 + trace) and 15 (main + trace): same command, plus VIBQA_WIND_TRACE / VIBQA_SKY_TRACE file paths in the environment
```
Scripts (`matrix.ps1`, `diag.ps1`, `paths.py`, `build_wt.py`) and raw traces (`logs\wind_d2_*.txt`, `logs\sky_d2_*.txt`) are in the session scratchpad `g130\`.

## Notes and doubts
- **Retail parity: unverified and not applicable.** Retail runs only at 60 Hz. Its sway phase also depends on its own random weather pick, so a path match would not show anything. `main`'s wind code is the 1:1 decompilation of Retail `UpdateWindMatrices`, and its rate is shown above to be frame-rate independent.
- **Image path metrics are noisy.** Rain and lightning cross the canopy. A median-difference metric was swamped by them. The traces are the decisive evidence.
- **Unusable control runs.** A rain-free attempt (`--ini Weather:bPrecipitation=0`, V#410–412) changed the INI fingerprint. That made the sweep capture new Retail timelines R#407–409, so its capture window overlapped a load. These runs are not used. The R#407–409 rows remain in the scratch DB.
- **Harness note.** `tools/motion_lab/terrain.py` now carries a comment on the `tree_storm_canopy` fixture: compare sway paths only between runs with the same pre-console weather. Pinning that weather would need the shared bridge template to force a weather before the first world frames. That was not done.
- The diagnostic staged builds (`builds\g130-diag-*`) were deleted after the runs. Scratch DB builds 14 and 15 point to the missing executables.
