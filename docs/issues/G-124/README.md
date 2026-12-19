# G-124: tree bark flashes a wrong blue-white texture above 60 FPS (open PRs #113 / #115)

**Status:** Root-caused and fixed in a prototype. It is a #113 render-thread race. #115 makes it much more frequent, but **#113 alone also shows it** in a night thunderstorm (8 of 120 frames in each of 2 runs; see [Follow-up checks](#follow-up-checks-2026-12-15-wind-sway-leaves-113-alone)). The fix (`86372c4` / `dadda4b` / `2676659`) removes it on all three stacks and leaves wind sway unchanged. The bisect below came from clear weather, where #113 alone looked clean.

## Bisect at 100 FPS (16 runs, 2026-12-15)

| Build | Valid runs | Glitched frames (of 600) |
|---|---|---|
| 151 `main` | V#9539, V#9545, V#9551, V#9553 | 0, 0, 0, 0 |
| 143 #113 | V#9550, V#9554 | 0, 0 |
| 155 #115 | V#9548, V#9555 | 0, 0 |
| 154 #113 + #115 | V#9540, V#9547, V#9549, V#9556 | 233, 207, 351, 275 |

- **Counting:** glitched frames are those with more than 3000 bluish pixels in the trunk strip, confirmed by eye. Clean frames have 0 to 20; fog has about 1500 to 1950.
- **Same frame on three builds:** frame 6300 on 154 shows the blue-white trunk (V#9549), while 143 (V#9550) and 155 (V#9555) are clean.
- **Invalid runs:** V#9541, V#9542, V#9544 and V#9546 never reached the tree. The console dropped the first letter of `cow`, so the game received `ow BravilWorld`. Runs with `--drain-workers` reached the tree. The scenario should wait longer between opening the console and pasting.

**Classification:** Game candidate / Rendering / Vulkan / Shader. Seen only on builds with the open upstream PRs [new-coke/viblivion#113](https://github.com/new-coke/viblivion/pull/113) (threaded rendering, texture pass cache) and [#115](https://github.com/new-coke/viblivion/pull/115) (fixed 60 Hz simulation, render interpolation). Not on `main`.

## What the player sees

At night in Bravil, after travelling out of town, walking in the wilderness and fast travelling back, some tree trunks (and a bush) are drawn with a blocky blue-white texture. It flickers on and off between frames. Up close it sometimes stops. Loading the area again clears it. The user also saw a single flash on a wilderness tree.

- User recording (2026-12-15, about 80 to 100 FPS): the trunk is wrong on 208 of 775 frames (27%).

## Harness reproduction

Scenario [`s_bravil_bark_night_travel`](../../../scenarios/scripts/s_bravil_bark_night_travel.txt):
1. Night (`set gamehour to 22`, `fw 00038EEE`), at the Bravil planter tree (`cow BravilWorld 16 -9`, then `setpos` 66219.25, -35017.63, 404.02, facing 250.11).
2. Travel out with `cow`, walk 6 s, travel back. This happens 4 times.
3. Every frame of five 120-frame looks at the trunk is captured.

| Run | Build | Shim FPS | Trunk |
|---|---|---|---|
| V#9529 | 154 (#113 + #115) | 100 | **wrong texture on about 37% of frames, every look** |
| V#9527 | 154 (#113 + #115) | 60 | clean |
| V#9530 | 143 (#113) | 60 | clean |
| V#9526 | 143 (#113) | 100 | clean (first look is fog, not the bug) |
| V#9528 | 151 (`main` `30628bd`) | 60 | clean |

Glitched frame: `E:\ViblivionQA\artifacts\vib_run_9529\vib_f01645.png`; the clean next frame: `vib_f01646.png`.

## Leads

- **#115:** its render interpolation runs only above 60 FPS. That is where the bug appears.
- **#113:**
  - It changes texture binding (`NiD3DPass` `PassCache`, keyed on object addresses).
  - Its SpeedTree leaf and frond shaders read positions from the render-thread `WorldSnap`.
  - It can be switched off at launch with `VIBLIVION_OPT=PassCache=0` / `RenderThread=0`.

## Root cause: a #113 render-thread race on the SpeedTree wind matrices (#115 exposes it)

**The race.** With #113's render thread, main hands the frame to the render thread and runs on into the next `OnIdle`.
- There it calls `BSTreeManager::Update` → `UpdateWindMatrices` → `SpeedTreeShader::SetMatrixRotation`. That rewrites the global `g_akShaderSlotMatrices` in place.
- The branch shader's `WindMatrices` constants read that array directly (45bbd7e `SpeedTreeBranchShader.cpp:186`, `:810`).
- #113 copies world transforms (`WorldSnap`) and the camera for the render thread, but not these matrices.
- A tree's passes are drawn at different points in the frame. Once main changes the wind between them, the trunk's later passes are placed differently from its first (blue-white, speckled). The depth-mismatch step is inferred, not captured.

**Why #115 is needed.** On render frames with no simulation step, #115 skips scripts, AI and cell updates. Main then reaches the wind update right after the handoff, while trees are still being drawn. Frame caps make main sleep and close the window. #115's render interpolation plays no part.

**Kill switches on build 156** (glitched screenshots of 33):

| Setting | Runs | Glitched |
|---|---|---|
| `RenderThread=0` | V#9570, V#9571 | **0, 0** |
| `PassCache=0` | V#9572, V#9573 | 7, 5 |
| `bPhysicsInterpolation=0` | V#9574, V#9575 | 6, 10 |

**Pinpointing the call.** Diagnostic builds 158 and 159 make main wait for the render thread at different points.
- Waiting just before `UpdateWindMatrices` gives 0 (V#9586–9588).
- Waiting just after it gives 12 (V#9589).

**Fix.** `SetMatrixRotation` writes a staging copy. `SpeedTreeShader::PublishWindMatrices()` copies it into the live array at the start of `Main::Swap`, after `WorldSnap::Clear()`, and in `DrawWorld`'s main-thread path.
- Commit `86372c4` on `d6eb48b`, build 160 `g124-fix-1`; 3 files, +31 lines; it only touches #113 code.
- Patch kept in the session scratchpad (`g124_fix.patch`).

| Build | Runs | Glitched |
|---|---|---|
| 160 fix, 100 FPS | V#9590, V#9592, V#9594 | **0, 0, 0** |
| 156 control, same batch | V#9591, V#9593 | 8, 9 |
| 160 fix, 60 FPS | V#9595 | 0 |

The fix runs at the same speed as the control: 294 and 292 real FPS against 290.

**On fork PR [gnarlyman/viblivion#16](https://github.com/gnarlyman/viblivion/pull/16) (2026-12-15):** the fix was cherry-picked as `dadda4b` on top of #16's head `2ae318e` and pushed. The bug stayed fixed:

| Build | Runs | Glitched (of 33) |
|---|---|---|
| 161 `pr16-ctl-2ae318e` | V#9597, V#9599 | 5, 9 |
| 162 `pr16-g124fix-dadda4b` | V#9596, V#9598, V#9600 | 0, 0, 0 |

Speed was the same on both builds, about 300–360 real FPS. I checked `vib_run_9599\Repro_back3_1.png` (blue-white trunk) and `vib_run_9596\Repro_back3_1.png` (normal bark) by eye.

**Formerly open:** leaf wind timers, wind sway with the fix, and the fix on #113 alone. All three are answered in [Follow-up checks](#follow-up-checks-2026-12-15-wind-sway-leaves-113-alone).

## Follow-up checks (2026-12-15): wind sway, leaves, #113 alone

**Method.** These checks used an in-engine script with 120 back-to-back screenshots (`Repro_sway_000` to `_119`, two frames apart). It runs at the Bravil planter tree in a thunderstorm (`fw 00038EF1`, the strongest wind), in two versions:
- Day, looking up into the canopy (`setangle x -40`).
- Night, with the trunk and canopy in view (`gamehour 22`, `x -15`).

The host was `s_repro_idle_long` with `--shim`, `--no-retail-clock` and `--no-load-pause`. Every run was headless, and each `Repro.log` ends with `DONE`.

**Why not the full Motion Lab.** *(Superseded: the Motion Lab itself was run later; see [Motion lab check](#motion-lab-check-2026-12-15).)* The Motion Lab pipeline (`tools/motion_lab`) is built for player and camera motion on Talos Bridge. It needs prepared scenarios, a scratch home and OpenCV. I used its method instead: consecutive frames, a displacement for each frame pair (phase correlation), and image differences between steps and between runs.

Scripts, metrics and raw logs are in the session scratchpad `w2\` (`sway.txt`, `sway60.txt`, `sway_night.txt`, `sway_metrics.py`, `cross.py`).

### 1. Wind sway with the fix matches `main`

| Setting | 151 `main` | 161 #16 | 162 #16 + fix |
|---|---|---|---|
| Day, `@fps 60` (capped) | V#9602 | V#9603 | V#9604 |
| Day, uncapped, shim 100 | V#9610 | V#9611, V#9647 | V#9612, V#9648 |
| Night, uncapped, shim 100 | — | V#9645 | V#9646 |

**Capped at 60.**
- 161 and 162 are **pixel-identical in the canopy on all 120 frames**. The staging only moves the matrices to the start of `Swap`. That is still before the frame's trees are drawn, so the wind is the same and does not lag a frame.
- `main` sways the same way. Its mean frame step is 1.76 against 1.75. It has no frozen steps and no spikes, and the canopy path is 2.3 × 1.9 px against 2.2 × 1.9. It is at the same phase (best frame offset 0).
- See `sway_day60_151_161_162.gif`.

**Uncapped.**
- 162 is **pixel-identical across two runs** (V#9612 and V#9648, 120 of 120 frames).
- 161 is not. V#9611 and V#9647 differ by a mean of 0.86 and a peak of 9.8. Only 64 of 120 frames match 162. The differences are on branch and trunk pixels.
- Step statistics, with no freezes in any run:

| Build | Mean step | p95 | Spikes |
|---|---|---|---|
| 151 | 1.17 | 1.48 | 0 |
| 161 | 1.10–1.25 | — | 0–2 |
| 162 | 1.07–1.11 | 1.44–1.55 | 0–1 |

- `main` differs from both #16 builds by about 7 grey levels in absolute terms, the same for 161 and 162. That is a whole-scene difference in weather and lighting between the stacks, not sway.

**Night.** 161 shows the blue-white trunk on **44 of 120** consecutive frames: trunk blue minus red up to 50.7, with 47 spike steps. 162 shows it on **0 of 120** (at most 14.2, 1 spike). See `sway_night_161_vs_162.png`: 161 frame 4 is glitched, 161 frame 6 is clean, and 162 frame 4 is clean. See also `sway_night_161_vs_162.gif`.

### 2. Leaf wind timers are harmless

**Code reading (`dadda4b`).**
- `UpdateWindTimers` writes `fRockTime`, `fRustleTime` and `pGroupedVertexConstants[4/5].r` on main.
- The render thread copies them into the leaf constants in `SpeedTreeLeafShader::UpdatePipelineForInstance`.
- The leaf shader has a **single pass** (`sp1StagePass`), drawn with `ZFUNC LESSEQUAL` and depth writes on. No later pass of the same leaves depends on matching its depth, which is how the trunk breaks.
- If the race hits, one leaf draw uses the next frame's rock or rustle phase, a one-frame step of a slow oscillation. That does not tear and is too small to see.
- A float write is atomic, so no single value can be torn.
- The leaves' branch sway uses `WindMatrices`, which the fix already stages.

**Measurement.** 162 uncapped is pixel-identical across two runs, canopy included (240 frames). Leaf drawing therefore did not vary from run to run even though the timers are not staged. No prototype is needed.

### 3. The fix on #113 alone

**Builds.**
- `45bbd7e` (#113 head) plus a cherry-pick of `86372c4`. It applied cleanly as `2676659` in worktree `E:\ViblivionQA\worktrees\wt_pr113_g124` and compiles: build **166** `pr113-g124fix-2676659`. Pushed to the fork as branch [`fix/g124-speedtree-wind-pr113`](https://github.com/gnarlyman/viblivion/tree/fix/g124-speedtree-wind-pr113) at `4cece9f`. The code is the same as `2676659`; only the author and the trailer differ.
- Control: build **165** `pr113-ctl-45bbd7e`.

| Test | 165 #113 | 166 #113 + fix |
|---|---|---|
| `bark_flash.txt`, clear night (glitched of 33) | V#9627, V#9629: 0, 0 | V#9628, V#9630: 0, 0 |
| Night thunderstorm sway (glitched of 120) | V#9667, V#9669: **8, 8** | V#9668, V#9670: **0, 0** |
| Real FPS: bark / sway | 227, 214 / 276, 264 | 237, 207 / 277, 275 |

- **#113 alone has the bug.** It shows uncapped in strong wind. The trunk is the same blue-white (`pr113_alone_165_vs_166.png`: V#9667 frame 24 glitched, frame 25 clean, V#9668 frame 24 clean).
- **Why only in strong wind.** In clear weather the wind changes very little between frames, so a pass drawn with the next frame's matrices still matches the depth. A thunderstorm's wind changes enough to break it.
- **FPS is unchanged** within the noise of a shared host. Up to 10 games were running at once, so absolute FPS is lower than in earlier runs.

## Motion lab check (2026-12-15)

**Verdict: passed.** On the Motion Lab's own capture and analysis tools, build 175 (fork PR #16 final head `10386f2`, which contains the fix) has no repeated frames, no missing measurements and no trunk flicker, at 60 and 120 FPS. Its tree sway is continuous. Build 161 (`2ae318e`, without the fix) flickers at 120 FPS. At 60 FPS, 175 matches `main` (151). At 120 FPS, the #16 stack sways along a different path from `main`, but 161 does the same, so the fix does not cause it (see Doubts).

**Setup.** The run used `tools/motion_lab` unchanged except for two new still-camera fixtures in `terrain.py`, covered by a test in `test_terrain.py`. They reuse the Talos Bridge template's console slots and its `still` action, which gives no input and a fixed camera.
- `tree_storm`: `cow BravilWorld 16 -9`, then the planter tree position (66219.25, −35017.63, 404.02), facing 250.11, pitch −15. After placement the script sets `fw 00038EF1 1` and `set gamehour to 22`. The template's two `fw 00038EEE 1` lines stay, because `--weather-sync` needs them as its pins. Otherwise it would add clear-weather pins.
- `tree_storm_canopy`: the same, at noon with pitch −40. Here the canopy fills the analyzer's tracked region (upper middle of the frame). In the night view, buildings supply most of the tracked points, so the median flow barely registers sway.

The scratch home is `E:\ViblivionQA\scratch\g124_motion_20261215`. It is copied from `pr113_motion_20261214` and uses Retail timeline R#321. Scratch build IDs 8, 9 and 10 are registered from the same exes as 151, 161 and 175. The renderer was headless Vulkan, inline, present mode 0. Real draw rate is uncapped in every run, and 120 FPS means 120 frames per game second. In that mode, the fixed 60 Hz simulation leaves every second frame without a step, which is the condition that triggers the bug.

```powershell
$env:VIBQA_HOME='E:\ViblivionQA\scratch\g124_motion_20261215'; $env:MOTION_TIMELINE='321'
$env:VIBQA_SHIM_DLL='C:\Users\mschon\repos\viblivion-qa\tools\vib_shim\out\vib_sdl2_shim.dll'
.\.venv\Scripts\python.exe tools/motion_lab/prepare.py
.\.venv\Scripts\python.exe tools/motion_lab/capture.py --config $env:VIBQA_HOME\probe\config.toml sweep --build-id <8|9|10> --shim --shim-fps <60|120> --weather-sync --scenarios s_motion_fp_tree_storm_6,s_motion_fp_tree_storm_canopy_6 --parallel-viblivion 2 --report-out $env:VIBQA_HOME\m_<tag>.json
.\.venv\Scripts\python.exe tools/motion_lab/analyze.py 356..379
.\.venv\Scripts\python.exe tools/motion_lab/landmarks.py <run>
.\.venv\Scripts\python.exe tools/motion_lab/pair.py --images-only 361,367 364,367 358,360 357,360 362,366 365,366 371,363 ...
.\.venv\Scripts\python.exe tools/motion_lab/review.py   # WebUI Motion Lab, project g124_motion_20261215, with presets
```

Ignore the sweep headline (`STATE/SYSTEM FAILURE`): the Retail timeline supplies load timing only.

**Results, night storm** (`s_motion_fp_tree_storm_6`). There are 70 frame pairs at 60 FPS and 142 at 120.
- "Repeated" counts frames with identical luma, that is, freezes.
- "Low support" counts pairs where the optical-flow tracker kept fewer than 30 of about 140 scenery points, or none.
- "Step change" is landmarks.py's mean / p95 / alternating acceleration in px.
- "Trunk flicker" is not a Motion Lab metric. It counts frames whose trunk strip reads more than 20 for blue minus red: clean frames read 9–14, glitched frames 70–85.

| FPS | Build | Runs | Repeated | Missing flow | Low support | Step change mean / p95 / alt (px) | Trunk flicker |
|---|---|---|---|---|---|---|---|
| 60 | 151 `main` | V#358, V#368 | 0, 0 | 0, 1 | 0, 2 | .009/.019/.001, .021/.058/.002 | 0, 0 |
| 60 | 161 no fix | V#357, V#369 | 0, 0 | 0, 0 | 0, 0 | .011/.025/.003 (both) | 0, 0 |
| 60 | 175 fix | V#360, V#374 | 0, 0 | 0, 0 | 0, 0 | .011/.025/.003 (both) | 0, 0 |
| 120 | 151 `main` | V#361, V#372 | 0, 0 | 0, 0 | 0, 0 | .007/.022/.000 (both) | 0, 0 |
| 120 | 161 no fix | V#364, V#376 | 0, 0 | **11, 8** | **73, 43** | **refused**: too few landmarks near 4876–4878 | **42, 24** |
| 120 | 175 fix | V#367, V#378 | 0, 0 | 0, 0 | 0, 0 | .009/.020/.000 (both) | 0, 0 |

- V#368's single missing pair and its higher step change come from a lightning flash at frame 2404. Mean luma jumps from 35 to 45 there, and the trunk is brown.
- At 60 FPS, 161 and 175 are bit-identical in every metric, as are each build's two runs at 120.

**Results, canopy** (`s_motion_fp_tree_storm_canopy_6`).
- Every run has 0 repeated frames, 0 missing flow and a median support of 140.
- pair.py mean / peak screen step change in px:
  - 60 FPS, 151 vs 175 (V#371 vs V#363): .0077/.030 vs .0077/.026.
  - 120 FPS, 151 vs 175 (V#362 vs V#366): .0053/.023 vs .0055/.022.
  - 120 FPS, 161 vs 175 (V#365 vs V#366): .0056/.025 vs .0055/.022.
- Even and odd frames move the same mean distance, so there is no 60 Hz step pattern. For V#366 the means are 0.043 and 0.044 px.

**By eye.**
- [`motionlab_night120_151_161_175.png`](motionlab_night120_151_161_175.png) shows frames 4876–4879, brightened ×2.5. 161 (V#364) shows the blue-white trunk on 4877 and 4879, every other frame. 151 (V#361) and 175 (V#367) are brown on all four.
- [`motionlab_night60_151_161_175.png`](motionlab_night60_151_161_175.png) is clean on all three builds.
- [`motionlab_viewer_161_vs_175_120fps.png`](motionlab_viewer_161_vs_175_120fps.png) is the WebUI Motion Lab with the "night storm 120 FPS: 161 vs 175" preset. The 161 bar chart has orange missing-measurement marks, and 175's has none.

**Doubts.**
- **The Motion Lab has no direct flicker metric.** It shows the flicker indirectly: missing flow, collapsed tracker support, and landmarks.py refusing to measure. All flow values are sub-pixel, because a still camera in wind moves the scenery about 2–6 px per second.
- **The #16 stack, with or without the fix, sways differently from `main` at 120 FPS.**
  - Canopy speed is 5.6 px/s on 161 and 175, against 2.2 px/s on `main`.
  - `main`'s 120 FPS path matches its 60 FPS path within 0.10 px RMS. The #16 120 FPS path is 4.4 px RMS from its own 60 FPS path.
  - 161 and 175 are identical here, so this comes from #16 (#113/#115), not from the G-124 fix. It is not a stutter or freeze, but it is an open #16 question about how wind time advances on frames without a simulation step. Not triaged.
- **The shim DLL is the built 2026-12-14 one.** `vib_sdl2_shim.cpp` has uncommitted edits from another worker that are not in it.
- Raw logs and the matrix and summary scripts are in session scratchpad `w4\`.

## PR #117 (NiAVObject fog fix) does not fix it

[new-coke/viblivion#117](https://github.com/new-coke/viblivion/pull/117) (`5a52cc7`) keeps the inherited `BSFogProperty` when a NIF carries a plain `NiFogProperty`. It looked like a match, but it does not fix G-124.

#113 and #115 conflict in `Main::DrawWorld`, so both stacks were merged by hand: keep #113's `#ifdef VIBLIVION` block, drop the comment line #115 deletes. Each build ran `bark_flash.txt` twice:

| Build | Commit | Runs | Glitch shots (of 33) |
|---|---|---|---|
| 156 control (`30628bd` + #113 + #115) | `d6eb48b` | V#9565, V#9567 | 11, 6 |
| 157 fix (control + #117) | `f4373e4` | V#9564, V#9566 | 11, 13 |

**Same glitch:** the trunk is drawn the same way on both builds (`vib_run_9564\Repro_back4_1.png` and `vib_run_9565\Repro_back2_5.png`).

## In-engine repro script

[`docs/repro/bravil_bark/bark_flash.txt`](../../repro/bravil_bark/bark_flash.txt) loads Bravil at night and goes to the tree. It travels out and back four times and takes 8 screenshots of the trunk after each return.

The harness runs used `s_repro_idle_long` with `--shim-fps 100` and `sHarnessConsole=0.5:repro <path>`:

| Run | Build | Script / cap | Glitch shots |
|---|---|---|---|
| V#9557 | 154 | no `@fps`, uncapped (about 638 real FPS) | **7 of 33** (e.g. `Repro_back1_5`) |
| V#9560 | 151 `main` | same script, uncapped | 0 of 33 |
| V#9543 | 154 | `@fps 100` | 0 of 33 |
| V#9552 | 154 | `@fps 240` | 0 of 33 |
| V#9558 | 154 | `iMaxFPS` 100 | 0 of 33 |

**The bug follows the real draw rate, not the game step.**
- It only shows when frames are drawn much faster than the game steps: uncapped, at about 170 to 640 real FPS.
- `@fps N` also caps drawing at N, which hides it. That is why the script has no `@fps` line.

**Travel is not needed.** The first screenshot, right after `cow BravilWorld`, already glitches.

**Final script, rerun unchanged (2026-12-15):**

| Run | Build | Glitch shots |
|---|---|---|
| V#9561 | 154 | **11 of 33** |
| V#9562 | 154 | **10 of 33** |
| V#9563 | 151 `main` | 0 of 33 |

- **Measure:** trunk strip mean blue minus red. Glitch shots read 26 to 33; clean shots read about 10. No shot falls in between.
- **Checked by eye:** `vib_run_9562\Repro_back4_6.png` shows the glitch; `vib_run_9561\Repro_back3_2.png` and `vib_run_9563\Repro_back4_6.png` are clean.
- **Repro.log:** each run ends `DONE (0 passed, 0 failed, 0 errors)`. The script has no `@expect`, so the screenshots are the verdict.

**Final head check (2026-12-15):** fork PR #16 at `10386f2` (build 175, which also carries the G-126 and G-119 fixes): V#9783 and V#9784 both 0 of 33 glitched; Repro.log DONE; screenshot checked by eye.

