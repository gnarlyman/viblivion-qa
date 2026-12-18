# G-127 evidence: on the #16 stack, flames move only on 60 Hz ticks above 60 FPS

- **PR:** [`gnarlyman/viblivion#27`](https://github.com/gnarlyman/viblivion/pull/27), branch `fix/g127-particles-per-frame-pr16`, fix `1651bea`.
- **Builds:** base = fork #16 `10386f2` (#113 + #115, build 175); fix = `1651bea` (build 223).
- **Runtime setting:** every run here uses `--ini HAVOK:bPhysicsInterpolation=1`, the game default (H-501: the harness otherwise writes `0`). The run manifests record it (`"HAVOK:bPhysicsInterpolation": "1"`), and the first-person hands, which interpolate only with it on, now change between non-tick frames (a hand edge moved by up to 21 levels where the earlier `=0` runs showed 0).
- **Domain:** Game Issue (`viblivion`) / Rendering / animation cadence of #115's fixed 1/60 s simulation tick.
- **Confidence: Medium** (the fix covers particle systems only, and the scenario cannot show the cadence; see section 5).

## 1. `@repro` script and verdict

- Script: [`../repro/g127_fire_240.txt`](../repro/g127_fire_240.txt) (`@fps 240`); control [`../repro/g127_fire_60.txt`](../repro/g127_fire_60.txt) (`@fps 60`).
  - `coc WarehouseLock`, first person, an open fire `0006717F` placed 150 u ahead, pitch 20, HUD off (`tm`), 16 shots one frame step apart.
- Verdict: [`../repro/g127_metric.py`](../repro/g127_metric.py). Flame motion cannot be read through a console function, so the verdict is a metric over the screenshots.
  - Flame box: rows 315-371, columns 285-359 (between the hands). A pair of successive shots is unchanged if no pixel in the box differs by 10 levels or more.
  - **PASS if no pair is unchanged.**
- Command: `vibqa run-viblivion s_repro_idle_long --build-id <N> --shim --shim-fps <fps> --ini "General:sHarnessConsole=0.5:repro <script>" --ini General:fHarnessQuitAfter=45 --ini HAVOK:bPhysicsInterpolation=1`.

| Build | FPS | Run | Unchanged pairs | Max diff per pair | Verdict |
|---|---|---|---|---|---|
| base 175 | 240 | V#11783 | 4/15 | 84, **1**, 30, 36, 79, **1**, 48, 46, 97, **1**, 28, 29, 109, **1**, 36 | **FAIL** |
| base 175 | 240 | V#11787 | 4/15 | identical to V#11783 | **FAIL** |
| base 175 | 240 | V#11791 | 4/15 | identical to V#11783 | **FAIL** |
| fix 223 | 240 | V#11784 | 0/15 | 85, 34, 30, 34, 77, 43, 45, 47, 97, 37, 27, 29, 109, 27, 36 | **PASS** |
| fix 223 | 240 | V#11790 | 0/15 | identical to V#11784 | **PASS** |
| fix 223 | 240 | V#11794 | 0/15 | identical to V#11784 | **PASS** |
| base 175 | 60 (control) | V#11797 | 0/15 | 87-136 | PASS |
| fix 223 | 60 (control) | V#11801 | 0/15 | identical to V#11797 | PASS |

- Base fails 3/3, fix passes 3/3; repeats are identical to the digit. The margin is wide: the base's repeated pairs differ by at most 1 level, the fix's smallest pair by 27.
- At 60 FPS the two builds give identical values (every frame is a tick there).

Flame box, shots `b_0..b_7` at 240 FPS, base 175 (top) and fix 223 (bottom); in the top row shot pairs 1-2 and 5-6 are identical:

![](repro_strip_b175_top_fix223_bottom_240.png)

| fix 223 @ 240, shot `b_0` (V#11784) |
|:---:|
| ![](repro_fix223_240_b0_v11784.png) |

## 2. Scenario with Retail parity

- Scenario: [`s_g127_fire_cadence_fps`](../../../../scenarios/scripts/s_g127_fire_cadence_fps.txt) (`status: confirmed`, 16 shots on consecutive 60 Hz frames f02170-f02185).
  - Continue (first person), `tgm`, `tai`, `coc WarehouseLock`, `player.PlaceAtMe 0006717F 1 150 0`, `player.SetAngle X 20`, `tm`.
- Sweeps: `vibqa sweep --build-id 175 --shim --shim-fps 240 --weather-sync --scenarios s_g127_fire_cadence_fps --parallel-viblivion 2 --parallel-retail 1 --ini HAVOK:bPhysicsInterpolation=1`, then `--build-id 223` (same Retail golden).
- **Limitation:** harness shots are placed on Retail's 1/60 s frame grid, and every 1/60 s step contains one simulation tick, so successive harness shots always differ on both builds. The scenario can check the flame's look against Retail and that the fix changes nothing at tick-aligned frames; it cannot show the 240 FPS cadence. The `@repro` does that.

| Run | Build / FPS | Headline | Visual | Unchanged pairs (60 Hz grid) | Flame box mean |
|---|---|---|---|---|---|
| R#12062 | Retail @ 60 | (golden) | | 0/15 | 173.4 |
| V#12067 | base 175 @ 240 | 98.10% | 96.26% | 0/15 | 182.1 |
| V#12083 | fix 223 @ 240 | 98.10% | 96.26% | 0/15 | 182.1 |

- Base and fix are the same against Retail (98.10% each); their shots differ by a mean of 0.0007 levels. The fix does not change what a tick-aligned frame looks like, and the flame matches Retail's (NEAR_MATCH).

| Retail @ 60 (R#12062, f02170) | base 175 @ 240 (V#12067) | fix 223 @ 240 (V#12083) |
|:---:|:---:|:---:|
| ![](scen_retail60_f02170_r12062.png) | ![](scen_base175_240_f02170_v12067.png) | ![](scen_fix223_240_f02170_v12083.png) |

## 3. Root cause (in the code)

#115 moves `UpdateTempEffects`, `UpdateProcessLists`, `UpdateCellAnimations` and `RunAnimations` into a fixed 1/60 s tick. `SimInterp` interpolates node transforms between ticks, but not particle systems, so above 60 FPS a particle system only changes on frames that run a tick (3 of 4 frames repeat at 240 FPS). The fix records each particle system updated in the tick and, in `Main::OnIdle` after `RenderThreadSync()`, advances it by `fInterpAlpha` of a tick with `Do_UpdateSystem`; effect-shader particles get the same lead on the draw timer. Emission stays on the tick. See [`../README.md`](../README.md).

## 4. Standalone `Oblivion64.exe` steps (no harness, on a #16 build)

Option A, the repro script: copy all of [`../repro/g127_fire_240.txt`](../repro/g127_fire_240.txt), open the console and press `Ctrl+V`. It saves `Repro_b_0..15.png` one frame apart at a fixed 240 FPS. On the base, every fourth pair of pictures shows the same flame.

Option B, by hand (needs a 240 Hz display to see it):

1. Keep `[HAVOK] bPhysicsInterpolation=1` (the default). Load a save, open the console and enter:
   ```text
   SetNumericINISetting "iMaxFPS:Display" 240
   coc WarehouseLock
   ```
2. After the load, in first person, open the console and enter:
   ```text
   player.PlaceAtMe 0006717F 1 150 0
   player.SetAngle X 20
   tm
   ```
3. Close the console and watch the fire. **Bug:** the flames animate in 60 Hz steps while the rest of the view is smooth. Enter `tm` again afterwards.

## 5. Confidence and doubts

- **Medium:**
  - For: base fails 3/3 and fix passes 3/3 on the same script with a wide margin; with `bPhysicsInterpolation=1` as the brief requires; the cause is in the code; 60 FPS is unchanged.
  - Against: Retail cannot run the case (it has no fixed tick, and harness shots are on a 1/60 s grid); the fix is new code, not a byte match. The scenario only shows that the flame's look matches Retail and that the fix is invisible on tick-aligned frames.
  - The fix covers particle systems and effect-shader particles only. The README lists what stays at 60 Hz on #16: flipbook / texture-transform flame animation and fire-light flicker (not checked).
- 144 FPS was not checked (a one-frame shot step there spans about 3 frames, so all builds show 0/15).
