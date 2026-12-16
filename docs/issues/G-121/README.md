# G-121: First-Sight Cold `VkPipeline` Compilation Stalls Gameplay (`~396–400 ms` on macOS / MoltenVK -> Metal Compiler, Blocking `Present`)

| Field | Value |
|---|---|
| **ID** | `G-121` |
| **Domain** | Game Issue / Vulkan RHI & macOS MoltenVK Pipeline Compilation (`PrepareDraw` / `CreatePipeline` / `VkPrewarm`) |
| **Category / Title** | First-Sight Uncached `(Shader + RenderState)` `VkPipeline` Creation Blocks the RHI Worker (`~396–400 ms` on macOS / MoltenVK -> Apple Metal Compiler) and Stalls Gameplay in `Present` |
| **Status** | **OPEN — confirmed on macOS (`origin/main`, watchdog + `RHI.log` `1` pipeline = `~396 ms`); NOT fixed by [`new-coke/viblivion#113`](https://github.com/new-coke/viblivion/pull/113) (`45bbd7e0`, which worsens cold-cache misses); #113's added variant stalls moved off-thread on fork `codex/combined-pr113-pr115` `10386f2` (G-119), base stall remains** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |
| **Related** | [`new-coke/viblivion#113`](https://github.com/new-coke/viblivion/pull/113), [`G-119`](../G-119/README.md) |

---

## Summary & macOS Watchdog / `RHI.log` Evidence

Confirmed via macOS watchdog stack capture + `RHI.log` (`2026-12-15`):

1. **First-sight outdoor ~396–400 ms shader/pipeline hitch:**
   - Walking outdoors brought an object/weather/effect on screen requiring a `(VS, PS, renderState)` `PipelineKey` that had not been drawn before and was absent from both the shipped `VkShaders/pipelines.manifest` and the user's `VkShaderCache/pipelines.manifest`.
   - In `VulkanDevice::PrepareDraw` (`src/RHI/Vulkan/VkDraw.cpp:816-827`), a cache miss on `m_kPipelines` calls `CreatePipeline(k)` **synchronously on the RHI Vulkan worker thread**.
   - On Windows desktop drivers with `VK_EXT_graphics_pipeline_library` (`m_bGPL = true`), fast-linking typically takes `1–3 ms`. On **macOS / MoltenVK** (`m_bGPL = false`), `CreatePipeline(k)` executes monolithic `vkCreateGraphicsPipelines`, where MoltenVK translates SPIR-V to Metal Shading Language (MSL) and invokes **Apple's Metal shader compiler synchronously** — confirmed by `RHI.log` on the exact hitch frame (`1` pipeline, **`~396 ms`**).
   - Because `VulkanDevice::Present` (`src/RHI/Vulkan/VkFront.cpp:940-953`) caps the main/render thread to at most `iRHIQueueDepth` (2 frames) ahead of `m_aExecutedApiFrame`, the game sat blocked inside `Present` for the full ~400 ms compile.
   - Once built, `RecordPipeline` writes the new entry into `VkShaderCache/pipelines.manifest`, and `PrewarmMain` (`src/RHI/Vulkan/VkPrewarm.cpp`) pre-builds it at startup in later sessions — so each uncached combination hitches once on first sight (most noticeable when entering new outdoor regions, weather, or combat effects).

2. **Companion hitches captured in the same macOS watchdog session (separate non-shader causes):**
   - **Two door-entry hitches (`~220 ms` and `~270 ms`):** Entering a building; full stacks confirmed the main thread waited synchronously for the interior cell's objects to load, attach 3D, and get lit before returning control to gameplay.
   - **Three expected pauses:** Loading screens and save operations.

---

## Interaction With Open PR [`new-coke/viblivion#113`](https://github.com/new-coke/viblivion/pull/113) (`45bbd7e0`)

- **PR #113 as written (`45bbd7e0`) does NOT fix `G-121` (or the `220–270 ms` door waits), and increases cold-cache macOS hitches:**
  1. **Synchronous `CreatePipeline(k)` remains blocking:** `RenderThread=1` adds only 1 extra frame (~16 ms) of CPU cushion before hitting the same 2-frame RHI `Present` cap — nowhere near enough to absorb a ~400 ms Metal compile. Door transitions also keep `Main::Swap` and synchronous cell object loading/lighting on the main thread (and streamed `IOManager::UpdateQueue` / `ModelLoader::UpdateAttachDistant3DQueue` tasks sync via `RenderThreadTouch(RT_TOUCH_LOADS)` and run `PostProcess()` on main).
  2. **`noClip = 1 / 2` misses pre-PR `pipelines.manifest` keys:** Shipped `VkShaders/pipelines.manifest` entries recorded before PR #113 have `noClip = 0`, whereas PR #113 switches unclipped draws to `noClip = 1` and `TrimmedOf` `noClip = 2`, missing prewarmed `noClip = 0` pipelines. (`VkDevice.h` notes `TrimmedOf` targets Switch `NVK` separate-stage compilation; Apple Metal already links VS+PS together into a single `MTLRenderPipelineState`.)
  3. **Dynamic outdoor `LandFuse` shaders (`ParallaxShader.cpp` / `LandFuseShader.h`):** PR #113 creates up-to-16-sampler fused multi-layer terrain pixel shaders on first sight of each 2–8 layer bitmask outdoors. Because those shader objects do not exist at startup (and `PrewarmMain` stops waiting for uncreated shaders after 180 s), startup prewarm cannot compile them ahead of time.
- **Scope of the [`G-119`](../G-119/README.md) async `TrimmedOf` fix:**
  - Falling back to `noClip = 1` (or `noClip = 0`) while `PrewarmMain` compiles `vs_trim` in the background eliminates the *additional* `TrimmedOf` stalls introduced by PR #113 (`G-119`) with zero visual pop-in, **but does not solve `G-121`** when *no* base `(VS, PS, renderState)` `VkPipeline` exists yet.

---

## Standalone In-Game Reproduction (`Oblivion64`)

1. On macOS (MoltenVK) — or any cold-cache setup with `Display:bVkProfile=1` — start with a fresh user cache (remove `VkShaderCache/pipelines.manifest` so only the shipped `VkShaders/pipelines.manifest` is prewarmed).
2. Launch the game, load an outdoor save, and travel into new exterior regions, weather states, or spell/creature encounters that draw a shader + render-state pair not present in `VkShaders/pipelines.manifest`.
3. Inspect `RHI.log` (and `VkProfile.csv` / `FPSFrames.csv`): first sight of an uncached pipeline stalls `Present` (`~300–400 ms` per monolithic Metal pipeline on macOS), while re-visiting the same effect in a subsequent session after `VkShaderCache/pipelines.manifest` is saved does not hitch.

---

## Code-Level Assessment (w3, no macOS run)

- **#113's extra MoltenVK cost** is the no-clip and trimmed variants. Each one is a new `VkShaderModule` and so a new `PipelineKey`, absent from the manifest and from the GPL pre-raster library. On MoltenVK (`!m_bGPL`) every variant is a full monolithic Metal compile, about 400 ms here. The [`G-119`](../G-119/README.md) fix (fork `codex/combined-pr113-pr115` `10386f2`) draws with the `noClip=0` pipeline until the variant is ready and builds the variant on a worker thread. That removes #113's added stalls on every driver, MoltenVK included, at the cost of one extra background pipeline per variant.
- **Not fixed by it:** the base first-sight stall on `main`, which is a cold `noClip=0` pipeline with no fallback, created on the RHI worker. Removing it needs candidate 2 (async create plus skipping the draw for a few frames) or a broader manifest (candidate 1). LandFuse (candidate 3) still applies if #113 lands.
- **Unverified:** whether MoltenVK serializes the background compile against the draw queue. Measure on a Mac with `RHI.log` "render-thread compile" lines.

## Candidate Fixes

1. **Expand & Re-Seed Shipped `VkShaders/pipelines.manifest`:**
   - Record a much broader shipped starter manifest covering exterior biomes, weather transitions, water/HDR/bloom states, and creature/magic effects.
   - If PR #113 merges, re-record `VkShaders/pipelines.manifest` with PR #113 enabled so `noClip` keys match, and skip `TrimmedOf` (`noClip = 2`) on MoltenVK / monolithic (`!m_bGPL`) drivers where the backend compiler already dead-strips unused vertex outputs at pipeline link time (also fall back to a warm `noClip = 0` pipeline whenever `noClip = 1` is not warm yet).
2. **Non-Blocking Async Pipeline Creation on Draw Miss (`!m_bGPL` / Opt-In):**
   - When `m_kPipelines` misses in `PrepareDraw` and no compatible `noClip = 0/1` fallback pipeline exists, enqueue `PipelineKey k` onto the background prewarm pool instead of blocking the RHI worker for ~400 ms, and skip only that uncached draw for ~1–3 frames until `MergePrewarmed` publishes it (trading brief 1–3 frame pop-in on newly encountered objects/effects for zero 400 ms gameplay freezes).
3. **Zero-Pop-In `LandFuse` Fallback (if PR #113 merges):**
   - When a fused multi-layer `LandFuse` terrain pipeline is not yet warm in `m_kPipelines` (or pre-create common 2–4 layer `LandFuse` `PixelShader` bitmasks at startup for `PrewarmMain`), have `LandRun::Flush` draw the already-warm retail single-layer `LANDAD_A` passes for 1–2 frames while the fused pipeline compiles asynchronously — avoiding both the ~400 ms terrain hitch and any terrain pop-in.
