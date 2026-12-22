# G-152: grass wind steps at 60 Hz above 60 FPS on #115

- **Classification:** Game Issue (`viblivion`) / Rendering / Foliage. It is introduced by the fixed 60 Hz simulation tick in new-coke/viblivion#115.
- **Status** — **Covered by [#115](https://github.com/new-coke/viblivion/pull/115)** (`92a7dd3`). [fork #38](https://github.com/gnarlyman/viblivion/pull/38) merged into the PR branch. Grass wind stepped at 60 Hz. Identical pairs at 240 FPS fell from 4/15 to zero on build 279. The separate motion amplitude difference remains unverified.
- **Found:** #115 hunt, 2026-12-16. Builds: #115 head `ea6d9bc` = 270, upstream `main` `04cedf5` = 164.
- **Fix:** branch `fix/g152-grass-wind-pr115`, commit `92a7dd3` on `gnarlyman/viblivion`, on top of `ea6d9bc`. Build 279 has the same code as `8407940`.

## Cause

`TallGrassShader.cpp:960-969` reads `BSShaderManager::pTimerFunction(0,1)`, which is `ShaderTimer` = `appCalendar.GetHour() * 3600` (game seconds). On #115, `appCalendar.Update` runs only inside the tick loop (`Main.cpp` ~L2737); on `main` it runs once per frame. So above 60 FPS the grass wind phase changes only on frames that run a tick.

The diagnostic builds (283 = 164 + logging, 284 = 270 + logging, 285 = 279 + logging) logged this per frame, at 240 FPS, clear weather, timescale 30:

| Build | Grass clock `t` per frame | Wind phase per frame |
|---|---|---|
| 164 | 0.125 game-s every frame (30 × 1/240) | 0.0033 rad every frame |
| 270 | 0, 0, 0, then 0.50 game-s (ticks 1, 0, 0, 0 at alpha 0, .25, .5, .75) | 0, 0, 0, then 0.013 rad |
| 279 (fix) | 0.125 every frame, about one tick ahead (the lead convention of G-127 / G-134) | 0.0033 rad every frame |

Logs: `E:\ViblivionQA\scratch\g152\diag_164.log`, `diag_270.log` and `diag_279.log`. Runs V#12178–V#12183.

## Pictures

Script: [`repro/g152b_240.txt`](repro/g152b_240.txt) (Weye, clear, timescale 30, first person, HUD hidden, 16 shots one frame apart). Metric: [`repro/an.py`](repro/an.py) counts identical consecutive pairs (max diff below 3) in the grass crops.

| Build | 240 FPS runs | Identical grass pairs (of 15) |
|---|---|---|
| 270 (#115) | V#12166, V#12174 | 4 (pairs 1, 5, 9, 13, everything in the world frozen) |
| 164 (`main`) | V#12167 | 0 |
| 279 (fix) | V#12172, V#12173 | 0 |

At 60 FPS ([`repro/g152b_60.txt`](repro/g152b_60.txt)), 279 is inside #115's own run-to-run spread:
- 279 V#12177 is bit-identical to 270 V#12170.
- The other 279 runs (V#12175, V#12187, V#12188) differ from V#12170 by at most 17 levels on 57–749 pixels, mostly tree leaves at the top right.
- 270 itself differs by the same amount: V#12170 vs V#12189 differ on 749 px at up to 17 levels, and V#12189 vs V#12190 on 767 px.

## Open: extra near-grass motion on #115 (not explained, not fixed)

- At 240 FPS the nearest grass clump moves about 0.1 px per frame on 270 and 279, against about 0.003 px on 164.
- At 60 FPS the builds agree.
- **Ruled out:**
  - the calendar precision and the wind clock (above);
  - camera motion (rock, shore and far trees shift 0.000);
  - the canopy shadow offset (`Sky::UpdateWind` `ShadowProjTransform`): a lead on it (local commit `b7819e5`, build 286, V#12184 and V#12185) changed nothing.
- **Suspected:** the interpolated player position bending the nearby grass. Not tested. At 0.1 px per frame it is unlikely to be visible.

## Standalone steps (`Oblivion64.exe` only)

1. Set `iMaxFPS=240` (and `bPhysicsInterpolation=1` under `[HAVOK]`) on a 240 Hz display.
2. Open the console and paste:
   ```
   coc WeyeExterior
   set gamehour to 12
   fw 00038EEE 1
   set timescale to 30
   ```
3. Stand still and watch the tall grass. On #115 the sway moves in small 60 Hz steps; with the fix it moves on every frame.
   - The effect is subtle at the default timescale.
   - It is clearer with `set timescale to 300`.

## Confidence

**Medium.**
- The clock stepping is proven by per-frame logs, and the fix removes it at 240 FPS with no change at 60 FPS.
- The visible size is small, and part of the grass motion difference is still unexplained.
- Retail cannot run 240 FPS.
