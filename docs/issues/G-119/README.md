# G-119: First Scamp Summon & Cold Combat Spell Shaders Trigger `20–106 ms` Synchronous `PrepareDraw` Stutters in PR #113 (`TrimmedOf` + Cold `VkPipeline`)

| Field | Value |
|---|---|
| **ID** | `G-119` |
| **Domain** | Game Issue / Vulkan RHI Shader & Pipeline Compilation Stall (`PrepareDraw` / `TrimmedOf`) |
| **Category / Title** | First Scamp Summon & Mage Combat Spell Shaders Trigger `20–106 ms` Synchronous `PrepareDraw` Stutters in PR #113 (`TrimmedOf` `shaderc` `vs_trim` Compile + Cold `VkPipeline`; `6.6–8.9 ms` on `main`) |
| **Status** | **Open** after [#113](https://github.com/new-coke/viblivion/pull/113) (`94508f4`). First summon and combat pipelines can still compile on the draw path. Earlier #113 revision `c1ae0e3` removed the trim compile but still stalled for 72.4 ms. |
| **Earlier builds** | Fork #16 at `10386f2` moved compilation off the draw thread. The later #113 capture (build 260, V#11800) recorded 0 ms trim work but 72.4 ms and 12.2 ms pipeline stalls under concurrent load. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |
| **Related** | [`new-coke/viblivion#113`](https://github.com/new-coke/viblivion/pull/113), [`G-118`](../G-118/README.md), [`G-121`](../G-121/README.md) |

---

## Summary

Testing a user report of *"a stutter anytime a scamp gets summoned"* in Yellow Tick Cave and Weye (`FPSFrames.csv`, `FPSPhases.csv`, `FPSSections.csv`, `VkProfile.csv`, `RHI.log`, and `vib_stdout.log`) proved:

1. **Only the first cold Scamp summon / cold mage spell-effect combination stalls — repeated summons (`#2`, `#3`, `#4`) do NOT stutter.**
2. **Asset loading, audio, and `RenderThread` locks are NOT the cause:** `VkProfile.csv` `loader_lock_wait_ms <= 0.030 ms`, audio `sound miss` = `0.01–0.41 ms`, and `RenderThread` `RTT touchwait` <= `0.01 ms/frame` on cold summon (`0.10 ms/frame` max in live combat).
3. **Open PR #113 amplifies a mild `6.6–8.9 ms` cold pipeline hitch on `main` into `20.6–106.8 ms` frame stutters (`60–100+ ms` hitches during combat) under both `RenderThread=0` and `RenderThread=1`** because `VulkanDevice::PrepareDraw` calls `TrimmedOf()` synchronously inside the draw loop.

---

## Root Cause (`VkDraw.cpp:918-947`, `VkResources.cpp:2225-2275` in PR #113)

1. In [PR #113](https://github.com/new-coke/viblivion/pull/113), `VulkanDevice::PrepareDraw` skips clip-plane code using `db.vs->moduleNoClip` and then calls `TrimmedOf(k.vs, uiMask)` on the draw thread whenever `psInMask != 0xFFFF`.
2. On any cold `(hNoClip, uiPsMask)` combination (e.g., the first time a Scamp creature's skinned/glowing shader pair or a Conjurer's combat spell/summon effect shader renders with clipping disabled), `TrimmedOf()` executes `StripOutputs` + **`m_kCompiler.Compile(kSrc, false, "vs_trim", kSpirv, kLog)` (a synchronous full `shaderc` GLSL-to-SPIR-V compile)** + `vkCreateShaderModule` right in the middle of the frame.
3. Because `TrimmedOf()` returns a brand-new `VkShaderModule` (`k.noClip = 2`), the resulting `PipelineKey` also misses `m_kPipelines`, triggering synchronous `vkCreateGraphicsPipelines` stalls on top of the `shaderc` compile.
4. Subsequent Scamp summons (`#2`, `#3`, `#4`) hit the already-populated `m_kTrimOf` and `m_kPipelines` caches (`0` shaders/pipelines built, `<= 4.98 ms` uncapped and `<= 8.49 ms` at `120 FPS`).

---

## Empirical Attribution (`1920x1080`, `Display:bVkProfile=1`, `sHarnessShots=""`)

### 1. Cold Weye Exterior Scamp Summons (`s_weye_scamp_cold`, `player.cast 000AA05E player` x3, AI ON)
| Build / Mode | Summon #1 (`Start` + `DoSummon`) | Summon #2 (`>5 ms` / max) | Summon #3 (`>5 ms` / max) | `VkProfile.csv` Attribution on Summon #1 |
| :--- | :--- | :--- | :--- | :--- |
| **`origin/main` (`b624331c`, `iMaxFPS=0`, `run 8`)** | **`6.067 ms`** + **`6.579 ms`** (`0` > `15 ms`) | `<= 2.5 ms` | `<= 2.5 ms` | `3+1` pipelines + `1` shader (`4.35 ms`), `DoSummon` `4` pipelines (`3.34 ms`) |
| **PR #113 `RT=0` (`iMaxFPS=0`, `run 9`)** | **`24.291 ms`** + **`13.355 ms`** | `10.033 ms` *(OS gap; `draw_cpu=0.14 ms`, `0` pipes)* | **`4.286 ms`** (`0 > 5 ms`) | `f=4928`: `cpu_ms=25.064`, **`draw_cpu_ms=23.885`**, `pipelines=3 (12.772 ms)` + `~11.1 ms` `TrimmedOf` compile; `f=4930`: `shd=1 (7.512 ms)` |
| **PR #113 `RT=1` (`iMaxFPS=0`, `run 10`)** | **`20.594 ms`** + **`16.245 ms`** | **`4.985 ms`** (`0 > 5 ms`) | **`4.968 ms`** (`0 > 5 ms`) | `f=5041`: `cpu_ms=21.02`, **`draw_cpu_ms=19.527`**, `pipelines=3 (3.878 ms)` + `~15.65 ms` `TrimmedOf`; `f=5044`: `shd=1 (8.303 ms)` |
| **PR #113 `RT=1` (`iMaxFPS=120`, `run 11`)** | **`23.427 ms`** + **`15.560 ms`** | **`8.397 ms`** (`0 > 12 ms`) | **`8.493 ms`** (`0 > 12 ms`) | `f=564`: `cpu_ms=45.3`, **`draw_cpu_ms=36.697`**, `pipelines=3 (25.527 ms)` + `TrimmedOf` |

*(In pre-warmed `YellowTickCave`, where `CreatureScampStunted` `0003E9CB` is already loaded on cell entry, Summons `#1..#4` in `s_yt_scamp_ctrl` produced **`0` frames `> 5 ms`** on PR #113: `pr113_rt1` max `2.703 ms`, `pr113_rt0` max `2.993 ms`.)*

### 2. Live Yellow Tick Cave Conjurer Combat (`s_yt_combat_live` & `s_yt_combat_midcast`)
| Build / Mode | Frames `> 15 ms` | Worst Frame (`FPSFrames.csv`) | `VkProfile.csv` Peak Attribution |
| :--- | :---: | :---: | :--- |
| **`origin/main` (`b624331c`, `iMaxFPS=0`, `run 6`)** | **`0`** (`10,819` frames) | **`8.889 ms`** | `cpu_ms=11.367 ms` (`shd=1, 6.998 ms`) |
| **PR #113 `RT=0` (`iMaxFPS=0`, `run 7`)** | **`4`** (`14,670` frames) | **`59.973 ms`** | `f=2804`: `cpu_ms=60.733`, **`draw_cpu_ms=59.520`**, `pipe=1 (2.828 ms)` (`~56.7 ms` `TrimmedOf`), plus `25.86`, `21.00`, `16.56 ms` |
| **PR #113 `RT=1` (`iMaxFPS=0`, `run 5`)** | **`6`** (`23,741` frames) | **`84.139 ms`** | `f=5768`: `cpu_ms=83.783`, **`draw_cpu_ms=83.083`**, `pipe=1 (50.700 ms)` + `TrimmedOf`; plus `36.11`, `35.24`, `31.44`, `21.26`, `19.82 ms` |
| **PR #113 `RT=1` (`YellowTickCave02` `@60`/`@240`, `runs 29–30`)** | Multiple | **`106.813 ms`** (`run 29`) | `f=715`: `cpu_ms=106.813`, **`draw_cpu_ms=104.684`**; `run 30`: `64.537 ms`, `45.844 ms`, `39.432 ms` |

---

## Standalone In-Game Reproduction Steps (`Oblivion64.exe` only)

1. Launch a PR #113 build of `Oblivion64.exe` (with cold shader cache) with `Display:bVkProfile=1` and `General:bFPSLogFrames=1`.
2. Load an exterior save (e.g. Weye) where no Scamp has been rendered yet, open the console (`~`), and run:
   ```text
   player.addspell 000AA05E
   player.cast 000AA05E player
   ```
   *(Or run `coc YellowTickCave02`, `tgm`, and fight the Conjurer mages as they cast Summon Scamp and offensive spells.)*
3. Inspect `FPSFrames.csv` and `VkProfile.csv`: the first cold Scamp summon and cold Conjurer spell draws trigger `20–106 ms` `draw_cpu_ms` / `pipeline_ms` hitches (vs `< 9 ms` on `origin/main`), whereas repeating the Scamp summon a second or third time runs hitch-free.

---

## Fix (fork PR #16 branch `codex/combined-pr113-pr115`, `10386f2`)

The no-clip and trimmed modules are new for #113, so they miss both the precompiled pre-raster library (only `m.module` is precompiled) and the shipped manifest (keyed with `noClip=0`). Each first sight therefore paid a `shaderc` compile plus a pipeline build on the draw thread.

`PrepareDraw` now draws with the regular module (`noClip=0`, the pre-#113 key) until the variant pipeline exists. The variant (`TrimmedOf` + `CreatePrewarmPipeline`) goes to a worker thread, deduplicated per key, with its shader owners pinned while queued. It is published through the existing prewarm merge at `Present`. `PurgeModule` bumps a generation so stale results are destroyed rather than published. `VK_RHI_SYNC_VARIANTS=1` restores the old path (the harness strips `VK_RHI_` env, so it was not A/B'd here).

**Verification** (`@repro` [`g119_repro.txt`](g119_repro.txt): `WarehouseLock`, three `player.cast 000AA05E player` scamp summons 5 s apart, then fire and frost `pms`; `--shim` 60 FPS, cold per-run cache, `Display:bVkProfile=1`, frames 500–1780 of `VkProfile.csv`):

| Build | Runs | Frames > 5 ms that compiled a pipeline/shader | Worst | Draw-thread pipeline ms |
|---|---|---|---|---|
| #113 `45bbd7e` (b143) | V#9686, V#9704, V#9710 | 3, 3, 2 | 233.5, 67.5, 135.2 ms | 29.7, 14.3, 12.4 |
| #113 + fix `d89a6e2` (b168) | V#9694, V#9711, V#9712 | **0, 0, 0** | — | 2.8, 6.8, 3.2 |
| fork #16 head `b016f18` (b174) | V#9743, V#9744, V#9745 | 2, 2, 2 | 68.5, 67.8, 67.1 ms | 7.9, 7.8, 8.0 |
| fork #16 head + fix `10386f2` (b175) | V#9738, V#9739, V#9740 | **0, 0, 0** | — | 6.4, 2.8, 2.8 |

Both fixes are on the fork:
- the fix on #113 alone (`d89a6e2`), on branch [`fix/g119-variant-async-pr113`](https://github.com/gnarlyman/viblivion/tree/fix/g119-variant-async-pr113);
- the fix on the #113 + #115 stack (`10386f2`), on fork PR #16.

On the fork stack (#113 + #115 + #16), runs are quiet apart from compiles (0 non-compile frames over 5 ms in all six runs). The remaining hitches are the 68 ms frame 1560 (fire hit) and the 11.6 ms frame 1319, both removed by the fix.

### Multi-FPS check (144 and 240 FPS, 2 runs per build)

Same script, `--shim --shim-fps 144/240`, cold per-run sandbox cache, `Display:bVkProfile=1`. The window is the 60 FPS window scaled by fps/60 (same game time): frames 1200–4272 at 144 and 2000–7120 at 240.

**Method validity.** Under the shim the game's frame time is virtual. Effective FPS is exactly 144.0 / 240.0 and p99 is 6.94 / 4.17 ms in every run, so `FPSFrames.csv` cannot show a hitch. `VkProfile` `draw_cpu_ms` is draw-thread CPU time, and it is real. The medians are 0.22–0.25 ms, and the hitches land at the same game time as at 60 FPS (fire hit at 60-FPS frame 1560 → 3713–3722 at 144 and 6169–6186 at 240) with the same size. The metric is therefore the real stall the draw thread would add to a frame at that rate. Every hitch found is over 11 ms, which misses the 6.94 / 4.17 ms frame budget.

| Build | FPS | Runs | Compile hitches > 5 ms | Hitches (ms) | Draw-thread pipeline ms |
|---|---|---|---|---|---|
| fork #16 head `b016f18` (b174) | 144 | V#9802, V#9803 | 2, 2 | 11.3 + 62.1; 12.0 + 64.9 | 7.5, 7.4 |
| fork #16 + fix `10386f2` (b175) | 144 | V#9804, V#9805 | **0, 0** | — | 2.5, 2.6 |
| fork #16 head (b174) | 240 | V#9806, V#9807 | 2, 2 | 11.3 + 69.7; 11.6 + 64.7 | 8.0, 7.7 |
| fork #16 + fix (b175) | 240 | V#9808, V#9809 | **0, 0** | — | 2.8, 2.5 |
| #113 `45bbd7e` (b143) | 144 | V#9810, V#9811 | 2, 2 | 12.1 + 77.8; 11.3 + 71.9 | 7.9, 7.9 |
| #113 + fix `d89a6e2` (b168) | 144 | V#9812, V#9813 | **0, 0** | — | 9.4, 2.6 |
| #113 (b143) | 240 | V#9814, V#9815 | 2, 2 | 11.6 + 69.2; 11.3 + 69.8 | 8.0, 9.3 |
| #113 + fix (b168) | 240 | V#9816, V#9817 | **0, 0** | — | 2.5, 3.2 |

There were no non-compile frames over 5 ms in any of the 16 runs (b168's 60 FPS noise did not recur). Verdict: **passed** at 144 and 240 on both stacks. One outlier: in b168 V#9812, 9.4 ms of pipeline work was spread over 5 compile frames, none of them over 5 ms.

Limits: b168 still showed 4 and 8 non-compile frames over 5 ms in two runs (V#9711, V#9712; no pipelines or shaders in those frames), and #113 had 0–3 such frames per run. These look like host noise and are not caused by the fix, but they are unexplained. `main` (b164) cannot be compared here: its `VkProfile` timings under the shim are clock-virtualized (identical 150 ms `draw_cpu` in every frame, V#9702/V#9722/V#9723).
