# G-84 evidence: point lights on darkened objects not blacked out (fork PR #25)

- **PR:** [`gnarlyman/viblivion#25`](https://github.com/gnarlyman/viblivion/pull/25), fix `058436c` (build 212), base upstream `main` `04cedf5` (build 164).
- **Domain:** Game Issue (`viblivion`), Vanilla Byte-Match / Rendering / Shader.
- **What the fix does:** in `SetLight3x` and `BSShaderLightingProperty::SetLight1x2x`, the point-light black-out tests `afScale < 1.0f` (Retail `0x7edaef` and `0x7ee126`) instead of `fTint > 1.0f`, which is never true.

## Why a test build

`afScale` is the object's `fForcedDarkness`. Only the Darkness magic effect sets it below 1, and no record in Oblivion.esm or the official DLC uses that effect; the console cannot create spells. So no vanilla game state, on any engine, reaches the changed code. The verdict uses the test-only builds from the PR work (not for merge), which multiply every object's `fForcedDarkness` by `VIBQA_TEST_FORCED_DARKNESS` ([`g84_forced_darkness_test.patch`](../repro/g84_forced_darkness_test.patch)):

| Test build | Commit | What it is |
|---|---|---|
| 213 | `e6f11d6` | `main` `04cedf5` + test patch |
| 214 | `a3cb1b9` | fix `058436c` + the same test patch |

All test-build runs set `VIBQA_TEST_FORCED_DARKNESS=0.5`.

## `@repro` script and metric

- [`../repro/g84_fire.txt`](../repro/g84_fire.txt): `tai`, `coc RoxeyInn`, pins the player in the common room (`setpos` / `setangle`), third person, waits 1 s and saves `Repro_g84_fire.png`. The camera ends up beside the fireplace chimney looking slightly up; the chimney, the painting and the player's face are lit by the fire (a point light).
- [`../repro/g84_metric.py`](../repro/g84_metric.py): mean brightness (0–255) of the picture below the repro title and above the HUD, outside a centre-bottom box. Fixed threshold **12**: `LIT` (point lights still light the darkened objects) or `BLACKED OUT`.
- Run through `s_repro_idle_long` with `--shim --ini "General:sHarnessConsole=0.5:repro <script>"`, no `--weather-sync`.

| Build | Run | Mean brightness | Verdict |
|---|---|---|---|
| `main` + test patch 213 | V#11812 | 14.36 | **LIT** (bug) |
| `main` + test patch 213 | V#11816 | 14.36 | **LIT** (bug) |
| `main` + test patch 213 | V#11824 | 14.36 | **LIT** (bug) |
| fix + test patch 214 | V#11811 | 5.98 | **BLACKED OUT** (Retail's code) |
| fix + test patch 214 | V#11817 | 5.98 | **BLACKED OUT** |
| fix + test patch 214 | V#11825 | 5.98 | **BLACKED OUT** |
| `main` 164, no patch | V#11831 | 30.63 | LIT (nothing darkened) |
| fix 212, no patch | V#11832 | 30.63 | LIT (nothing darkened) |

- Each build gives the same number on every run. The margin is 14.36 vs 5.98 around a threshold of 12.
- Without the test patch, `main` and the fix give the same value (30.63): in vanilla nothing changes.

| `main` + patch (V#11812) | fix + patch (V#11811) | `main` 164 (V#11831) | fix 212 (V#11832) |
|---|---|---|---|
| ![](test213_main_patch_V11812.png) | ![](test214_fix_patch_V11811.png) | ![](main164_V11831.png) | ![](fix212_V11832.png) |

## Scenario versus Retail

[`s_g84_point_light_fire`](../../../../scenarios/scripts/s_g84_point_light_fire.txt): Roxey Inn common room in first person, AI off, the five persistent NPCs near the spawn disabled (as in `s_inn_roxey`), player pinned in front of the fireplace. Nothing is darkened in vanilla, so this is a no-change check: Retail, `main` and the fix must match.

Sweeps with `--shim --weather-sync --parallel-viblivion 1 --parallel-retail 1`, Retail golden R#11954:

| Build | Run | Result vs Retail | Headline | Visual | State |
|---|---|---|---|---|---|
| `main` 164 | V#11959 | NEAR_MATCH | 99.17% | 98.42% | 99.9% |
| fix 212 | V#11975 | NEAR_MATCH | 99.17% | 98.42% | 99.9% |

- The fix's shots are pixel-identical to `main` (0.000% of pixels differ by more than 8 levels at frame 1990) and both match Retail.
- Reports: `E:\ViblivionQA\scratch\evid4\sweep_b164.json`, `sweep_b212.json` (local).

| Retail R#11954, frame 1990 | `main` 164 V#11959 | fix 212 V#11975 |
|---|---|---|
| ![](scn_retail_R11954_f1990.png) | ![](scn_main164_V11959_f1990.png) | ![](scn_fix212_V11975_f1990.png) |

## Confidence: **High**

- Base (`main` + test patch) shows the bug 3/3 and the fix shows the black-out 3/3 on the same script.
- The verdict is a metric with a fixed threshold and a clear margin (14.36 vs 5.98, identical on every run).
- Retail cannot run the case (no vanilla Darkness source), and the fix byte-matches Retail's test (`fld1; fcompp; test ah,0x41; jne` on `afScale`, disassembly in the PR).
- The root cause is proven in the code: `fTint` is the shadow-LOD dimmer, always in [0, 1].

## Remaining doubts

- The darkened state is synthetic: the test patch halves every object's forced darkness, not one actor's as a Darkness spell would. It exercises the same `afScale < 1` path.
- The picture after the fix is darker overall because every object is darkened; the real effect would be limited to the actor under Darkness.
- The threshold (12) was chosen after the first pair of pictures; the values do not vary between runs.

## Standalone `Oblivion64.exe` steps

No vanilla repro exists: the Darkness effect (`DARK`, "DO NOT USE - Darkness" in Oblivion.esm) is used by no spell, and the console cannot make one. With a plugin that adds a Darkness ability (any mod):
1. Load any save; open the console and run `coc RoxeyInn`.
2. Give the Darkness ability to an NPC who stands next to the fire (`prid <NPC>`, `addspell <Darkness ability>`).
3. **Before:** the fire still lights that NPC. **After (and Retail):** the fire and candles do not light them.

For the code path without a mod, use the test builds above with `VIBQA_TEST_FORCED_DARKNESS=0.5` and run [`g84_fire.txt`](../repro/g84_fire.txt) (`repro g84_fire.txt` in the console).
