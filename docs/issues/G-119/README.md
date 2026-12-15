# G-119: First Scamp Summon & Cold Combat Spell Shaders Trigger `20–106 ms` Synchronous `PrepareDraw` Stutters in PR #113 (`TrimmedOf` + Cold `VkPipeline`)

| Field | Value |
|---|---|
| **ID** | `G-119` |
| **Domain** | Game Issue / Vulkan RHI Shader & Pipeline Compilation Stall (`PrepareDraw` / `TrimmedOf`) |
| **Category / Title** | First Scamp Summon & Mage Combat Spell Shaders Trigger `20–106 ms` Synchronous `PrepareDraw` Stutters in PR #113 (`TrimmedOf` `shaderc` `vs_trim` Compile + Cold `VkPipeline`; `6.6–8.9 ms` on `main`) |
| **Status** | **OPEN — minor cold pipeline hitch on `origin/main` (`6.6–8.9 ms`, `0` frames `> 15 ms`); amplified `3x–10x` to `20.6–106.8 ms` in open upstream PR [`new-coke/viblivion#113`](https://github.com/new-coke/viblivion/pull/113) (`45bbd7e0`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |
| **Related** | [`new-coke/viblivion#113`](https://github.com/new-coke/viblivion/pull/113), [`G-118`](../G-118/README.md) |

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

## Suggested Fix for PR #113

Never run synchronous `shaderc` compilation (`TrimmedOf`) on the draw thread during `PrepareDraw`:
- On a `m_kTrimOf` miss, immediately return the already-compiled `hNoClip` module (`k.noClip = 1`) so the draw completes without stalling, and push `(hNoClip, uiPsMask)` + its `PipelineKey` onto the background `VkPrewarm` thread queue (`PrewarmMain`), publishing the trimmed `VkShaderModule` into `m_kTrimOf` only once background compilation and pipeline creation finish.
