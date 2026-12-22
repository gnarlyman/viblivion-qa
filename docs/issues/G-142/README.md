# G-142: rain ripples on water disappear above 60 FPS

- **Domain:** Game Issue (`viblivion` High-FPS Parity) / Rendering / Water (`WaterShaderDisplacement`). Present on `main` `04cedf5`. The initial fixed tick alone left the render-side timer unchanged.
- **Status** — **Covered by [#115](https://github.com/new-coke/viblivion/pull/115)** (`666d3bd`). [fork #29](https://github.com/gnarlyman/viblivion/pull/29) closed. Rain ripples now use a separate 60 Hz step. The local prototype scored 3.167 at 240 FPS against a 2.4 threshold. Actor depth remains open as G-150.
- **What players see:** in rain, water at 60 FPS is covered in rain rings. At 144 and 240 FPS it is nearly smooth, with only a few large rings.

| `main` 60 FPS (V#10953) | `main` 240 FPS (V#10954) | fix 240 FPS (V#10976) |
|:---:|:---:|:---:|
| ![](ripples_main_60_v10953.png) | ![](ripples_main_240_v10954.png) | ![](ripples_fix_240_v10976.png) |

## Cause (`src/BSShader/WaterShaderDisplacement.cpp`, `Render`, about lines 476-480 and 560-561)

1. **Shared timers.** `Render` runs twice per frame: one rain pass and one wading-wake pass (`bIsMoving`). Both add the frame time to the same `afTime[3]` / `afUpdateTimer[1]`.
   - Rain steps every 25 ms and wading every 33 ms. Each step goes to whichever pass crosses its threshold first, so the split depends on the frame rate.
   - A diagnostic build (227, not pushed) measured 63 rain steps per second at 60 FPS and 80 at 240.
   - This is the visible cause in steady rain.
2. **Truncated drop count.** The drop count `(int)(iNumRipplesPerSecond * afTime[3])` discards the fraction every frame (the [G-118](../G-118/README.md) pattern).
   - In `fw 00038EF2` (266 drops per second) this alone only starves above about 530 FPS. Lighter rain would lose drops at lower frame rates (unverified).
   - Carrying the remainder alone (build 222) evened out the drops per second (488 against 480) but did not bring the ripples back (V#10958).

## Fix

- Under `#ifdef VIBLIVION`, frames shorter than 15 ms feed both timers in whole 1/60 s ticks, counted separately for the rain and wading passes. Each tick then does what a 60 FPS frame does.
- Frames of 15 ms or longer run the original code, so 60 FPS is unchanged.
- One file, +27 lines.

## Verification

- **Scripts:** [`hover_60.txt`](hover_60.txt), [`hover_144.txt`](hover_144.txt), [`hover_240.txt`](hover_240.txt). The player hovers over the Talos Bridge river in rain (`fw 00038EF2`), looking down, with `--shim --shim-fps <fps>` and no `--weather-sync` (H-500).
- **Metric:** [`ripple_metric.py`](ripple_metric.py) measures ripple contrast on the water; higher means more rings.

| Build | 60 FPS | 144 FPS | 240 FPS |
|---|---|---|---|
| `main` 164 | 3.114 (V#10953), 2.952 (V#11007) | **1.732** (V#10993), **1.769** (V#11004) | **1.877** (V#10954), **1.810** (V#10992) |
| fix 228 (`17caf44` tree) | 2.816 (V#10977), 3.107 (V#11005) | 3.063 (V#10978), 2.857 (V#11006) | 2.883 (V#10976), 2.753 (V#10994) |

- **Passed:** ripples are restored at 144 and 240 FPS.
- **Unverified:** that 60 FPS output is bit-identical. Two 60 FPS runs on `main` differ from each other, so the scene varies run to run. 60 FPS frames (16–17 ms) take the original code path.
- **Not compared with Retail.**
- V#10976, V#10977, V#10978 and V#11004 ended `timeout` under host load, but each `Repro.log` reached `DONE`.

## Other candidates from the same audit (not confirmed by a run)

- **Lightning bolt tail** (`BoltShaderProperty.cpp:27-31`). The segment cleanup truncates to whole segments, with at least 1 per frame, so the bolt's tail lasts a different time at each frame rate.
- **Combat approach check** (`CombatController.cpp:5238`). It counts a change of more than 3 u per call as "closing". If it runs every frame, a slow approach is "not closing" at high FPS. It needs a trace.
- **Wading wake** (`WaterShaderDisplacement.cpp:497-552`). The wake impulse is drawn every frame, so 4× as often at 240 FPS. Probably small.
- **Checked fine:** Gamebryo emitters, fatigue and magicka regen, pulsing lights, shader alpha fades, sun glare, and the player turn scale.

Full notes: `E:\ViblivionQA\scratch\hfps\NOTES.md` (local).