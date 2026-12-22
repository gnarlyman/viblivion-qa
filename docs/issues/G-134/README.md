# G-134: under #115, rain, clouds and sky update only on 60 Hz ticks

- **Domain:** Game Issue (`viblivion`) / Rendering / Sky and precipitation. Introduced by #115 `f896df4`; inherited by fork #16 `10386f2`. `main` `04cedf5` and #113 are not affected.
- **Status** — **Covered by [#115](https://github.com/new-coke/viblivion/pull/115)** (`8d0775e`). [fork #18](https://github.com/gnarlyman/viblivion/pull/18) closed. Rain and clouds stepped at 60 Hz. Identical frame pairs at 240 FPS fell from 4/7 to 0/7 on build 270.
- **Player-visible:** yes, above 60 FPS. Rain streaks freeze on every second frame at 120 FPS and on three frames of four at 240 FPS, so the rain moves in 60 Hz steps while the rest of the view moves smoothly. Storm clouds step the same way. The effect is the same kind of high-FPS judder #115 removes for actors and the camera.

## Cause
- #115 moved `TES::UpdateCellAnimations` into the fixed 60 Hz tick loop in `Main::OnIdle` (`src/Oblivion/Misc/Main.cpp:2709` at `f896df4`). On `main` it ran once per display frame.
- `TES::UpdateCellAnimations` calls `Sky::Update` (`src/TESShared/TES.cpp:4234`). That one call advances every sky clock:
  - **Rain:** `Precipitation::Update` adds the elapsed time to `g_fPrecipitationTimer` (`src/TESShared/Sky/Precipitation.cpp:874`). The rain vertex shader reads the timer at draw time (`src/BSShader/PrecipitationShader.cpp:213`). The streak positions are a function of it, so a frame without a tick draws the same rain.
  - **Clouds:** `Clouds::Update` adds wind × time × layer speed to `g_afCloudScroll[0..1]` (`src/TESShared/Sky/Clouds.cpp:89`), which `SkyShader` reads at draw time.
  - **Sun, moons, sky colours:** these follow the game hour, which `appCalendar.Update` also advances only on the tick. At the default timescale the sun moves about 0.002 degrees per tick, so this part cannot be seen.
- #115's description lists audio, UI, SpeedTree wind, water, faders and LOD as advancing every display frame. Rain and clouds are not on that list, and no `SimInterp` path covers them.

## Evidence
Repro script [`g134_rain_steps.txt`](g134_rain_steps.txt) (`@repro`, `@fps 240`). It stands on Talos Bridge in rain (`fw 00038EF2 1`) looking up, saves 8 pictures 2 frames apart (`@screenshot` always lets one frame pass), then repeats in clear weather (`fw 00038EEE 1`) at `timescale 2000`. At 240 FPS a tick lands on every fourth frame, so pairs 2 frames apart alternate between one tick and none.

Command: `vibqa run-viblivion s_repro_idle_long --build-id N --shim --shim-fps 240 --no-load-pause --no-retail-clock --ini "General:sHarnessConsole=0.5:repro <abs path>"`. All runs report `DONE (0 passed, 0 failed, 0 errors)` in `Repro.log`. Metric: mean absolute difference of the upper 55 % of the frame (sky and rain) between consecutive pictures. Script `E:\ViblivionQA\scratch\g134\diffs.py`.

| Build | Runs | Rain: identical pairs | Rain diffs | Clear sky: identical pairs | Clear diffs |
|---|---|---|---|---|---|
| #115 (163) | V#9941, V#9942 | **4 / 7** | 0.000, 0.243, 0.000, 0.242, ... | **4 / 7** | 0.000, 0.070, 0.000, ... |
| #16 (175) | V#9977, V#9978 | **4 / 7** | 0.000, 0.260, 0.000, 0.253, ... | **4 / 7** | 0.000, 0.070, 0.000, ... |
| `main` (164) | V#9943, V#9944 | 0 / 7 | 0.130–0.160, even | 0 / 7 | 0.041–0.043, even |
| #115 + fix (182) | V#9975, V#9976 | **0 / 7** | 0.125–0.133, even | **0 / 7** | 0.015 / 0.067 alternating |

- The clear-sky series on 182 still alternates. That residue is the sun and sky colour, which follow the game hour and are left on the tick. The test speeds time up 67× (`timescale 2000`) to make it measurable. At the default timescale it is far below one pixel.
- **Picture:** [`rain_diffs_240.png`](rain_diffs_240.png). One row per build: picture r1, then the ×8 differences of four consecutive pairs. On #115 and #16 every second difference is black.

**Consecutive frames (motion lab).** The storm canopy fixture from G-130 (`s_motion_fp_tree_storm_canopy_6`, scratch home `E:\ViblivionQA\scratch\g124_motion_20261215`, timeline R#321) records every frame. "Held" is the share of consecutive frames in which the left sky (x 0–150, y 0–300) and the static tower (x 450–640, y 60–400) are bit-identical. Script `E:\ViblivionQA\scratch\g134\held.py`. Scratch build 16 = QA build 182.

| Build | 120 FPS held | 240 FPS held |
|---|---|---|
| `main` (scratch 13) | 0.00 (V#384, V#396) | 0.00 (V#388, V#400) |
| #115 (scratch 11) | **0.49** (V#385, V#397) | **0.70–0.74** (V#389, V#401) |
| #16 (scratch 10) | **0.50** (V#387, V#399) | **0.75** (V#391, V#403) |
| #115 + fix (scratch 16) | **0.00** (V#422, V#424) | **0.00** (V#423, V#425) |

The per-frame sky change on the fix matches `main`'s pattern: at 120 FPS the smallest step is 0.34–0.35 (`main` 0.36) and the coefficient of variation is 0.23–0.36 (`main` 0.26). #115 has a smallest step of 0 and a coefficient of variation of 1.08.

## Fix
- **Branch:** `gnarlyman/viblivion` `fix/g134-sky-per-frame-pr115`, commit `6cd2c29`, on `codex/physics-fixed60-interp` `f896df4`. One file: `src/Oblivion/Misc/Main.cpp`, +95 lines, all under `#ifdef VIBLIVION`.
- **Approach:** `Sky::Update` and all weather state stay on the tick. `Main::OnIdle` records how far the rain timer and the two cloud scrolls moved per tick. `Main::DrawWorld` (main draw only) leads them by `per-tick step × bhkWorld::fInterpAlpha`, which is the clock time banked since the last tick, and restores the simulation values when the draw ends. The simulation never reads the led values. For a constant-rate clock this draws exactly the value `main` draws on that frame.
- **60 FPS:** a frame drawn right on a tick has alpha 0 and is drawn exactly as before.
- **QA build 182** = `main` `04cedf5` + fix branch (local merge `05ca8bf`, same shape as 163 = `a48b958`). That merge is kept on the local branch `qa/g134-build-main` in `..
iblivion`, which is not pushed.
- **Fork PR:** [gnarlyman/viblivion#18](https://github.com/gnarlyman/viblivion/pull/18), base `codex/physics-fixed60-interp`.

## Verification
- **Fix at 240 FPS:** passed. See the tables above (V#9975, V#9976; motion lab V#422–V#425 at 120 and 240).
- **60 FPS unchanged:** passed. The same script at `@fps 60` (`E:\ViblivionQA\scratch\g134\g134_rain_steps_60.txt`). 163: V#9992, V#9993. 182: V#9994, V#9996. All 8 clear-sky pictures are bit-identical across all four runs. V#9992 (163) and V#9996 (182) are bit-identical on all 16 pictures. The rain pictures of the other pairs differ by 0.63–0.82 between any two runs, including two runs of 163 (V#9992 vs V#9993). That is run-to-run rain phase, because the rain timer counts from the load. It is not a build difference.
- **Regression (`compare-builds 163 182 --shim --weather-sync`):** see [Regression](#regression).

## Regression
**Passed.** `vibqa compare-builds 163 182 --shim --weather-sync` (60 Hz shim, Retail clock on) on 5 weather and exterior scenarios. Reports: `E:\ViblivionQA\scratch\g134\cb_163_182*.json`.

| Scenario | Pass 1 (163 / 182) | Result | Reruns (163 / 182) | After rerun |
|---|---|---|---|---|
| `s_coast_fort` | V#10004 / V#10005 | IDENTICAL, 99.99 % | — | — |
| `s_swamp_telepe` | V#10006 / V#10007 | IDENTICAL, 99.99 % | — | — |
| `s_unlocked_fps_240hz_simulation_parity` | V#9999 / V#10000 | IDENTICAL, 99.97 % | — | — |
| `s_world_weather_cmds` | V#10001 / V#9998 | CHANGED, 98.71 %, Retail Δ −0.18 pp | V#10008 / V#10010 | 99.27 %, Retail Δ −0.01 pp. Noise: see below |
| `s_weather_dawn_cloudy_overcast_audio` | V#10002 / V#10003 | CHANGED, 99.97 % (visual 100 %) | V#10009 / V#10011, V#10015 / V#10016 | Visual 99.64 %, then 100 %. Noise: see below |

- **`s_world_weather_cmds`:** pixels off by more than 8. Same build: 163 vs 163 1.10 %, 182 vs 182 2.22 %. Across builds: 1.22–2.18 %. V#9998 is the outlying run, and both builds show the same spread. The differences are snow and star particles in the night sky shots.
- **`s_weather_dawn_cloudy_overcast_audio`:** all three 163 runs and two of the three 182 runs are pixel-identical. V#10011 differs by 0.39 % in a distant creature and shoreline at the lower left, not in the sky. The save differences (`skill_usage_diffs`, ess 0.19) also appear between V#10015 and V#10016, whose pictures are identical.
- **Why a no-op at 60 Hz:** with the shim's 16/17/17 ms Retail clock, the step tolerance leaves the clock remainder at or below 0 after every frame, so alpha is 0 and the lead is never applied. The `@repro` check at an exact 1/60 s step also matches 163 bit for bit.

## Notes and doubts
- Sun, moons and sky colours still step at 60 Hz. They follow the game hour, and the calendar is simulation state, so they were left on the tick. This is invisible at the default timescale.
- The lead is linear in the last tick's rate. When the wind or the weather changes, a frame between ticks can be off by a fraction of one tick's change. This is invisible, and the next tick corrects it.
- Combined builds with #113's render thread (#16) need the restore to happen before the render thread reads the sky constants, like `SimInterp::ScopedPresentation::Restore()`. The constants are set while `DrawWorld` records the draw, so the restore at scope end should be safe. Tested on #16 on 2026-12-16; see below.
- `bPhysicsInterpolation=0` was not tested. The lead uses the same alpha and the per-tick step measured on that clock, so it should work the same way.
- Two early attempts at the 182 / 175 240 FPS runs used a broken script path and ran no script (V#9960–V#9963). One orphan run, V#9959, was killed and marked `cancelled`. None of these are used.

## On #16 (#113 + #115), 2026-12-16
Fork test PR [gnarlyman/viblivion#20](https://github.com/gnarlyman/viblivion/pull/20) stacks #18 on #16 (`b8008ec`, build 191) and adds #117 (`b4dd134`, build 188). #16 and #18 conflict in `Main::DrawWorld`; the merge keeps both #16's `bLocalInterp` and #18's `ScopedSkyVisualClock`.

| Claim | Verdict | Runs |
|---|---|---|
| Rain and clouds move every display frame at 240 FPS (`g134_rain_steps.txt`) | **passed** | Rain pairs identical in the sky: #16 175 **4 of 7** (V#10159); #16 + #18 191 **0 of 7** (V#10119, V#10162); #16 + #117 + #18 188 **0 of 7** (V#10160). 191 and 188 give the same values (0.125–0.144 per pair) as `main`. |
| Nothing changes at 60 FPS ([`g134_rain_steps_60.txt`](g134_rain_steps_60.txt)) | **passed** | V#10174 (175) vs V#10176 (188): the upper 55 % of all 16 pictures is bit-identical. |

The clear-sky series still alternates (0.015/0.067) on 188 and 191: that is the sun and sky colour, which stay on the tick as noted above. The H-280 shim stall did not occur. Retail was not run, since Retail cannot execute `@repro`; `main` is the per-frame reference. Picture: [`g134_rain_pr16_175_vs_188.png`](g134_rain_pr16_175_vs_188.png).
