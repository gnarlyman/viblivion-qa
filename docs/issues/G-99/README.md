# G-99: Grass Placement, Seeding & Rendering vs Retail `1.2.0416` After PR #82

| Field | Value |
|---|---|
| **ID** | `G-99` |
| **Domain** | 1. **Grass Placement & Seeding:** **Non-Issue (PRNG Parity / `H-158`)** — exact `0.000000` coordinate parity once PRNG seed matches; Retail `1.2.0416` itself moves whole clumps per launch.<br>2. **Grass Brightness / Post-Processing:** **Game Issue (`Bug A` & `Bug B`)** — see [`G-113`](../G-113/README.md) & Part II below. |
| **Sub-categories** | 1. **Placement & Seeding (`H-158`):** Shared unreseeded main-thread CRT `rand()` LCG + `uiPlaced==0` `AddGrass` bypass + shoreline transition grid (`WeyeExterior`)<br>2. **ImageSpace / Config (`Bug A`):** `bUseBlurShader` vs `HDR=1` on standalone launch -> [`G-113`](../G-113/README.md)<br>3. **RHI / Vulkan (`Bug B`):** `X8R8G8B8 -> A8R8G8B8` `StretchRect` resolve drops opaque alpha under `Bloom + MSAA >= 2` |
| **Category / Title** | Grass Placement, Seeding & Post-PR #82 Rendering Parity vs Retail `1.2.0416` |
| **Status** | **Placement & Seeding: PROVEN PARITY (`58815c5`, `b121`)** \| **HDR+Bloom / MSAA Resolve (`Bug A`/`Bug B`): OPEN on `origin/main` (`58815c5`, `b121`)** (`g99-proto-1` verified locally; no PR submitted to `new-coke/viblivion`) |
| **Tested Builds** | Retail `Oblivion.exe 1.2.0416` (`Oblivion.unpacked.exe`) vs clean `origin/main` `58815c5` (`build_id=121`, `E:\ViblivionQA\builds\main-58815c5\Oblivion64.exe`) and local prototypes |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

---

## Executive Answer: Grass Placement & Seeding vs Retail `1.2.0416`

> **User Question:** *"My initial inquiry about grass was about its placement, not its color. The placement of grass in viblivion seems different than retail. Is this a quirk of viblivion's modernization changing the seeding of grass? or is there a locational difference."*

**Direct Answer:**
1. **There is NO remaining locational, culling, terrain-quadrant, coordinate, or x64 bug in `viblivion` (`58815c5`) after [PR #82](https://github.com/new-coke/viblivion/pull/82) (`8a476f2`).** Across Weye Exterior and the Great Forest ([`s_g99_placement_weye`](../../../scenarios/scripts/s_g99_placement_weye.txt)), both engines evaluate the exact same **416** grass chunks (`0` missing, `0` extra) and place **9,847 / 9,847** grass tufts at **bit-identical `(X, Y, Z)` positions (`max_xyz_err = 0.000000`, `max_color_err = 0.000000`)** whenever `TESTerrainLODManager::CreateGrass` sees the same PRNG seed.
2. **`viblivion` did NOT change the grass seeding or PRNG algorithm.** Both Retail `1.2.0416` (`0x009859DD` / `0x009859D0`) and x64 `viblivion` (`0x1407E5F88` / `0x1407E5FB4`) use the exact same MSVC CRT linear congruential generator `(state * 0x343FD + 0x269EC3; (state >> 16) & 0x7FFF)` stored per-thread in CRT TLS (`[ptd + 0x14]` x86 / `[ptd + 0x28]` x64).
3. **Why clumps move between Retail and `viblivion` — AND between separate Retail launches (`r1`, `r2`, `r3`, `r0_sched`):**
   - **Original Bethesda architecture (`0x004EA8A0`):** Neither `UpdateGrass` (`0x004EBDA0`), `UpdateGrassForCell` (`0x004EB3F0`), nor `CreateGrass` (`0x004EA8A0`) calls `srand()` before sampling grass positions! `aiSeed` (`Hash_2DPosition(blockstart)`) is **only a chunk identifier tag** stored on instances for `RemoveFromTerrainChunk`, never a PRNG seed.
   - `CreateGrass` draws `RandomInt(0x7FFF)` and `RandomFloatNeg1To1()` from the **unreseeded main-thread global CRT `rand()` stream** (`srand((UInt32)time(0))`). `AddGrass` (`0x007C4F50`) re-seeds `srand(Hash_2DPosition(*pPos))` at `0x007C4FE4`, **only** when `uiPlaced > 0` and `GetGrassGroup` (`pPool != nullptr`) succeeds — so **every empty block (`uiPlaced == 0`, 2,049 / 2,487 = 82.4% of calls)** and any async deferred `.NIF` (`GetCachedGeometry == nullptr` when `bUseBackgroundLoading == true`) skips reseeding and lets `_holdrand` drift.
   - Consequently, **Retail `1.2.0416` itself does not place grass in fixed spots across real-clock launches** (`OBLIVION_FIXED_CLOCK=0`): Retail `r0_sched` and `r3` both grow large foreground clumps on the exact Weye lower slope where `r1` and `r2` show bare dirt (`f02030` `mean_diff` up to **`16.78`** RGB between two Retail runs vs **`8.40`** between baseline Retail and `viblivion b121`).
   - Even when QA locks `time(0)` via `OBLIVION_FIXED_CLOCK=1` (`binkw32` / `vib_sdl2_shim`), any upstream main-thread `rand()` consumer (`Random`, `ParticleShaderProperty`, `AudioManager`, `GetRandomWeather`, AI, boot-to-world timing before world anchor, `H-134` tick cadence) puts a different CRT `_holdrand` into `CreateGrass`, causing Retail and `viblivion` to match `0 / 416` chunks unforced while still matching `416 / 416` (`9,847 / 9,847` blades, `0.000000` diff) under a synchronized seed.

*(For the separate HDR+Bloom / MSAA brightness defects `Bug A` and `Bug B`, see Part II below and [`G-113`](../G-113/README.md).)*

---

## Part I: Grass Placement & Seeding Deep-Dive (`58815c5` vs Retail `1.2.0416`)

### 1. Byte-for-Byte Disassembly & C++ Call-Tree Audit

Every stage of the grass placement and seeding pipeline in `viblivion` `58815c5` was audited directly against Retail `Oblivion.unpacked.exe` (`1.2.0416`) x86 machine code and `Oblivion64.exe` (`b121`):

| Stage / Function | Retail `1.2.0416` Address | `viblivion` `58815c5` Location | Verified Behavior & Seeding Semantics |
|---|---|---|---|
| **Camera Trigger** (`PlayerCharacter::UpdateCamera`) | `0x00B3BB98`/`8C` path | `src/Oblivion/AI/PlayerCharacter.cpp:11018-11038` | Triggers `UpdateGrass(currentPos, kcurDir, fHalfFov - 0.25)` with `bUseBackgroundLoading = true`. Runtime traces log identical `cam`, `dir`, `ang = 0.404498` to 6 decimals at Weye poses. |
| **Cell Grid Traversal** (`TESTerrainLODManager::UpdateGrass`) | `0x004EBDA0` | `TESTerrainLODManager.cpp:1050-1203` | Evaluates current cell + up to 8 neighbors overlapping `fGrassEndDistance` (`3000.0`). Never calls `srand()`. `Oblivion_default.ini` and Retail `.data` match (`bDrawShaderGrass=1`, `fGrassStartFadeDistance=2000`, `fGrassEndDistance=3000`). |
| **Block Corner & Culling** (`TESTerrainLODManager::UpdateGrassForCell`) | `0x004EB3F0` | `TESTerrainLODManager.cpp:623-847` | Passes `blockstart = kOut - 256.0` to `CreateGrass` (fixed by PR `#82`), hashes `l = Hash_2DPosition(blockstart)` (`0x007C2990`, `TESObjectCELL.cpp:4005`) strictly as a chunk ID for `ContainsChunk`/`RemoveFromTerrainChunk`. Never calls `srand(l)`. |
| **Land Texture Mask & Params** (`TESObjectLAND::CalculateGrasParams`) | `0x004C0640` (`GetGrassParameters` `0x004C1030`) | `TESLand.cpp:1184-1316` | Retail `.data` verified: `0x00B08B5C` `iMaxGrassTypesPerTexure = 2`, `0x00B08B64` `iGrassDensityEvalSize = 2`, `0x00B08B6C` `fTexturePctThreshold = 0.3f`. Builds 3×3 vertex density weights per 512×512u block identically. |
| **Candidate Sampling** (`TESTerrainLODManager::CreateGrass`) | `0x004EA8A0` | `TESTerrainLODManager.cpp:1210-1353` | Samples `usCount × usCount` grid (`usCount = min(floor(512/fPositionRange), floor(512/iMinGrassSize))`, `iMinGrassSize=80`). Calls `RandomInt(0x7FFF)` (`0x0047E020`) and twice `RandomFloatNeg1To1()` (`0x0047E140`) (`0x004EABEA`, `0x004EAC02`). Never calls `srand()`. |
| **Per-Blade Color/Angle & Cache** (`TallGrassShaderProperty::AddGrass` / `GetCachedGeometry`) | `0x007C4F50` / `0x007C3C50` | `SkyShaderProperty.cpp:123-175` / `TallGrassShaderProperty.cpp:504-758` | Calls `srand(Hash_2DPosition(*pPos))` (`0x007C4FE4`) + 2 `rand()` calls per placed instance **iff `uiPlaced > 0` and `pPool != nullptr`**. Skips `srand` on `uiPlaced == 0` (`2,049 / 2,487` Retail calls) or when `bUseBackgroundLoading == true` returns `NULL` from `GetCachedGeometry` (`.NIF` queued via `GrassLoadTask` on `IOManager`). |
| **SpeedTree Reset** (`CTreeEngine::Compute`) | `0x007A45F0` (`0x007A4925`) | `TreeEngine.cpp:93, 131` | Calls `srand((unsigned int)time(NULL))` upon completion. In `s_g99_placement_weye`, all 28 calls ran on `IOManager` worker threads (`tid=25724` Retail, `tid=25632` `vib`), modifying only worker TLS `_holdrand`; any synchronous main-thread tree compute resets main-thread `rand()`. |
| **CRT PRNG Engine** (`srand` / `rand`) | `0x009859D0` / `0x009859DD` | `Oblivion64.exe` `0x1407E5FB4` / `0x1407E5F88` | Identical VC++ LCG `(state * 0x343FD + 0x269EC3; (state >> 16) & 0x7FFF)` stored per-thread in `[ptd + 0x14]` (x86 Retail) and `[ptd + 0x28]` (x64 `viblivion`). |

### 2. Why One Seed Difference Moves Whole Multi-Meter Clumps on the Weye Slope

Inspecting the actual `CreateGrass` parameters logged on the Weye slope (`g99_qa_normalized_h158_parity.png` row 1 yellow box) explains why a different PRNG draw relocates large foreground patches rather than looking like fine pixel noise:

- **Shoreline transition block `(2560, 61952)` (`GroundCoverLongGrass01.NIF`, form `000262E9`):** Covers `X = [2560, 3072]`, `Y = [61952, 62464]` directly across the Weye slope foreground/ridge visible from `Cam(f2030) = (3234.6, 62526.4, 458.3)`.
- Its 3×3 land-texture density mask is `[0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 1.0, 1.0, 1.0]` (`dens_mean = 0.556`), ramping bilinearly from `0%` along the lower shoreline boundary (`Y=61952`) through `25%–50%` across the bare slope to `100%` on the upper crest.
- With `iEval = 512`, `iMinGrassSize = 80`, and `fPositionRange = 80.0`, `CreateGrass` places only **`6 × 6 = 36` candidate tufts** spaced **`fStep = 85.33` units (~1.2 m)** apart, each randomly offset by **`±80.0` units** (`RandomFloatNeg1To1() * 80.0`) before snapping to terrain height/normal.
- Each spawned instance is not a single blade — it is a **wide multi-blade `.NIF` grass cluster** (`GroundCoverLongGrass01.NIF`). When `RandomInt(0x7FFF)` happens to pass 2–3 adjacent candidate slots in the `25%–50%` lower slope band and jitter them `-80u` downslope, they visually merge into a dense foreground patch on the sandy slope (`Retail baseline`, `Retail r3`, `vib RealClock #3`, `vib_run_2` in `s_g99_grass_parity`); when those same boundary rolls miss or jitter upslope, the lower slope renders as clean bare dirt (`Retail r1`, `Retail r2`, `vib RealClock #1/#2`).

### 3. Controlled Multi-Run Real-Clock Variance (`Retail 1.2.0416` vs `viblivion` `b121`)

Running `s_g99_placement_weye` across independent launches **with real wall-clock `time(0)`** (`OBLIVION_FIXED_CLOCK=0` free-threaded Retail `r1..r3`, plus `r0_sched` vs `viblivion b121` `tier0` `vib_run_3..5`) proves Retail `1.2.0416` itself shifts whole clumps identically across runs:

![G-99 Multi-Run Real-Clock Variance Retail vs viblivion](g99_placement_multirun_variance.png)

| Comparison Pair (Real/Default Clocks) | `f02030` Weye Slope Wide<br>`mean_diff` \| `% > 10` \| `% > 25` | `f02520` Bird's-Eye Top-Down<br>`mean_diff` \| `% > 10` \| `% > 25` | `f03020` Close-up<br>`mean_diff` \| `% > 10` | `f03780` Great Forest<br>`mean_diff` \| `% > 10` |
|---|---|---|---|---|
| **Retail `r0_sched` vs Retail `r1`** (both Retail!) | `8.35` \| `14.67%` \| `8.09%` | `30.78` \| `50.72%` \| `32.63%` | `26.33` \| `65.47%` | — |
| **Retail `r1` vs Retail `r2`** (both Retail!) | `8.50` \| `12.76%` \| `6.66%` | `32.52` \| `49.94%` \| `33.95%` | `33.67` \| `70.99%` | `20.44` \| `52.49%` |
| **Retail `r2` vs Retail `r3`** (both Retail!) | **`16.78`** \| **`22.51%`** \| **`13.02%`** | `30.18` \| `50.73%` \| `31.97%` | `31.46` \| `70.85%` | `20.22` \| `50.47%` |
| **Retail `baseline` (`run_1`) vs Retail `r3`** | `14.33` \| `26.75%` \| `13.93%` | `30.82` \| `56.59%` \| `34.79%` | `33.50` \| `80.30%` | `24.02` \| `56.12%` |
| **`vib tier0 #1` vs `vib tier0 #2`** (`vib_run_3` vs `4`) | `5.51` \| `12.03%` \| `5.32%` | `34.73` \| `52.05%` \| `35.80%` | `36.64` \| `74.98%` | `21.35` \| `55.59%` |
| **`vib tier0 #1` vs `vib tier0 #3`** (`vib_run_3` vs `5`) | `7.77` \| `13.25%` \| `7.74%` | `32.09` \| `49.19%` \| `33.50%` | `30.26` \| `69.76%` | `19.66` \| `49.13%` |
| **Retail `baseline` vs `vib b121` (`vib_run_2`)** | `8.40` \| `12.99%` \| `8.19%` | `31.53` \| `49.26%` \| `32.92%` | `30.22` \| `69.90%` | `18.64` \| `46.55%` |

Notice how Retail-vs-Retail variance (`16.78` on `f02030`, `32.52` on `f02520`, `33.67` on `f03020`) matches or exceeds Retail-vs-`viblivion` variance (`8.40`, `31.53`, `30.22`), and Retail `r3` (top-right panel) produces the exact same prominent Weye lower-slope foreground clump effect.

### 4. Synchronized-Seed & Coordinate Proof (`0.000000` Exact Locational Parity)

To rule out any hidden locational, culling, terrain-height, normal, vertex-color, or x64 bug, an isolated debugger/instrumented trace (`trace_retail_grass.py` WOW64 tracer on Retail `Oblivion.unpacked.exe` vs an unmodified-logic instrumented `wt_g99_placement` build of `58815c5`) dumped every `UpdateGrass`, `CreateGrass`, and placed instance across `s_g99_placement_weye`, both unforced and with `CreateGrass` forced to the identical per-chunk seed `srand((UInt32)aiSeed ^ iGrassID)`:

![G-99 Synchronized Seed Visual Parity Retail vs viblivion](g99_placement_sync_seed_parity.png)

![G-99 Weye Top-Down XY Grass Coordinate Scatter Map](g99_placement_xy_scatter.png)

| Measurement (`s_g99_placement_weye`: Weye + Great Forest) | Unforced Default (`retail_default` vs `vib_default`) | Synchronized Chunk Seed (`retail_chunk` vs `vib_chunk`) |
|---|---|---|
| **Unique placed `(cell, seed, grass)` chunks** | **`416 / 416`** (`Only in Retail: 0`, `Only in vib: 0`) | **`416 / 416`** (`Only in Retail: 0`, `Only in vib: 0`) |
| **`GC_NULL` / `AG_NULL` async load misses** | `0` / `0` | `0` / `0` |
| **Exact chunk blade-list matches** | `0 / 416` (`9855` vs `9835` blades; `max_err = 320.02u`) | **`416 / 416` (`9,847 / 9,847` blades match)** |
| **Max `(X, Y, Z)` / ground-shade color delta** | `320.02340u` (different random offsets in same blocks) | **`0.000000u` XYZ / `0.000000` shade (`flum`)** |
| **`f02030` Weye Slope Wide (`MAE` \| `pct > 25`)** | `8.40` \| `8.19%` | **`1.23` \| `0.18%`** |
| **`f02520` Bird's-Eye Top-Down (`MAE` \| `pct > 25`)** | `31.53` \| `32.92%` | **`1.42` \| `0.21%`** |
| **`f03020` Weye Close-up (`MAE` \| `pct > 25`)** | `30.22` \| `45.21%` | **`6.09` \| `4.31%`** *(wind/hand phase only)* |
| **`f03780` Great Forest Canopy (`MAE` \| `pct > 25`)** | `18.64` \| `29.93%` | **`3.04` \| `2.18%`** *(wind/hand phase only)* |

**Conclusion for Grass Placement:** Grass clump boundaries, species weights, densities, terrain heights, slope normals, vertex shades, and view-cone culling in `viblivion` `58815c5` match Retail `1.2.0416` to **0.000000 units**. Remaining visual clump shifts are strictly `H-158` (Oblivion's shared, unreseeded global CRT `rand()` stream). Wait: making grass placement deterministic per chunk across launches would itself be an intentional *enhancement* beyond Retail `1.2.0416` (since Retail itself moves clumps every launch), though seeding `CreateGrass` with `srand(aiSeed ^ iGrassID)` would also stabilize QA grass screenshots if desired upstream.

---

## Part II: Post-PR #82 ImageSpace & RHI Brightness Defects (`Bug A` & `Bug B` — see [`G-113`](../G-113/README.md))

While grass **placement** matches Retail, differential testing previously uncovered **two real post-processing / RHI defects in `viblivion` `58815c5` (outside `H-158` RNG)** that directly cause exterior grass and landscapes to look washed-out or noticeably darker than Retail depending on video settings (expanded game-wide in [`G-113`](../G-113/README.md)):

1. **Bug A — Standalone Default `HDR=1` Unintentionally Runs Bloom (`ISBLUR2000.pso` + `HDR004.pso`) Over Grass & Exteriors:**
   - Retail ships `Oblivion_default.ini` with `[BlurShaderHDR] bDoHighDynamicRange=1` (line 501) and **omits** `bUseBlurShader` from `[BlurShader]` (lines 504–516), relying on `BSShaderManager::bBlurShader = !BSShaderManager::bHDR && ...` (`0x004987AE`) to keep Bloom off whenever HDR is active.
   - Commit `4dcc07ff` enabled simultaneous `HDR + Bloom` in `viblivion` by removing `!BSShaderManager::bHDR` (`src/TESShared/Renderer.cpp:1401`, `src/Oblivion/Misc/Main.cpp:6311`, `src/BSShader/CopyShader.cpp:628-636`) while leaving `SettingT<INISettingCollection> Renderer::bUseBlurShader("bUseBlurShader:BlurShader", true)` (`src/TESShared/Renderer.cpp:1749`). Unlike the UI *"Defaults"* button (`src/Oblivion/Interface/Menus/VideoMenu.cpp:1729`), `Renderer::Init` never suppresses Bloom when `bUseBlurShader` is absent from the INI under HDR.
   - As a result, **every standalone launch of `Oblivion64.exe` with default/vanilla `Oblivion.ini`** runs `HDR004.pso` (which outputs `alpha = 1.0` across the entire frame via `mov r0.w, c0.x`) straight into `BlurShader_P20` (`ISBLUR2000.pso`, multiplying `srcAlpha * fAlphaAddExterior = 1.0 * 0.20`), flooding grass and exterior worlds with a **+18 to +36 RGB washed-out glow** (`RendererInfo.txt` reports both HDR and Bloom active). **QA sweeps completely missed this** because [`src/vibqa/sandbox.py`](../../../src/vibqa/sandbox.py#L357-L364) explicitly injects `bUseBlurShader=0` when `bDoHighDynamicRange=1`.
2. **Bug B — `Bloom=1` + `MSAA >= 2` (`HDR=0`) Darkens Exterior Grass & World (`X8R8G8B8 -> A8R8G8B8` Resolve Stale `Alpha=0`):**
   - Under `HDR=0, Bloom=1, MSAA=4`, `Main::DrawWorld` renders the scene into the 4× MSAA `D3DFMT_X8R8G8B8` backbuffer (`bHighDetail = Renderer::eMode >= 2`, `src/Oblivion/Misc/Main.cpp:3125-3150`) and resolves into `1x D3DFMT_A8R8G8B8` `TEX_MAIN_IMAGESPACE` via `MainRenderPass_CopyBackBuffer` (`StretchRect`, `Main.cpp:3048, 3282`).
   - `VulkanDevice::W_Clear` clears `X8R8G8B8` (`VK_FORMAT_B8G8R8A8_UNORM`) alpha using `Color >> 24` (`0.0f` from `Renderer::SetBackgroundColor`, `Renderer.cpp:524`), and `TallGrassShader::PresetStages` (`TallGrassShader.cpp:1221, 1275`) sets `D3DRS_COLORWRITEENABLE = 7` (RGB only). Because `src/RHI/Vulkan/VkFormats.cpp:17` only forces `.swizzle.a = VK_COMPONENT_SWIZZLE_ONE` on sampled image views and `VulkanDevice::W_StretchRect` (`src/RHI/Vulkan/VkResources.cpp:1359, 1411`) executes raw `vkCmdResolveImage`/`vkCmdCopyImage` whenever `si.format == di.format`, `TEX_MAIN_IMAGESPACE` receives **stale `alpha = 0.0`** instead of D3D9's opaque `1.0`.
   - `ISBLUR2000.pso` computes `mul r0.w, r0.w, c2.z` (`srcAlpha * fAlphaAddExterior`), zeroing the `0.20` exterior diffuse bloom boost (`vib_run_6` degrades to `Bloom+MSAA=0` within `0.04` RGB) and leaving sunlit grass, stone, water, and sky **`-10` to `-22` RGB darker than Retail** across `s_display_widescreen_msaa_bloom_matrix` (`R#7614` vs `V#7763`: `wMD = [-11.6, -12.3, -10.7]`) and `s_g99_grass_parity`.

Applying the local prototype fix (`g99-proto-1`, [proposed_fix.diff](proposed_fix.diff)) resolves **both** brightness/RHI defects cleanly with zero regression on normalized `HDR` or `Bloom + MSAA=0`:
- Standalone omitted-key `HDR=1` (`s_g99_probes`): `Bloom lighting` switches `yes -> no`, visual score jumps **`38.09% -> 55.11%`** (`headline 68.68% -> 77.52%`), `wMD` drops from **`[+36.0, +30.2, +19.4]`** to **`[+4.2, +2.7, +0.3]`** on Weye hillside grass (`f02340.png`), while explicit opt-in `HDR=1 + bUseBlurShader=1` stays supported (`Bloom lighting : yes`).
- `Bloom=1 + MSAA=4` (`s_g99_grass_parity`): visual score jumps **`38.58% -> 55.98%`** (`headline 69.23% -> 77.93%`), `OldBridge` sunlit grass `f03757.png` `wMD` moves **`[-12.9, -13.6, -10.2] -> [+0.3, +0.1, -0.1]`**; on `s_display_widescreen_msaa_bloom_matrix` `f01782.png` (`R#7614`), `wMD` improves **`[-11.6, -12.3, -10.7] -> [-0.4, -0.3, -0.3]`** (`wMAE [12.0, 12.8, 11.0] -> [2.6, 2.1, 1.8]`).

---

### Comprehensive Audit Matrix (Rendering & Post-Process vs `b121` & `g99-proto-1`)

All dedicated runs below (except official `R#5548`/`V#7751`, `R#5507`/`V#7752`, `R#7614`/`V#7763`, and `R#6258`/`V#7750`) were executed in isolated scratch QA environments (`E:\ViblivionQA\scratch\g99\qa_env`, `E:\ViblivionQA\scratch\g99_placement\qa_env`) without modifying `E:\ViblivionQA\db\vibqa.sqlite` or `scenarios/index.json`.

| Test Condition / Scenario | Retail Run | `b121` (`58815c5`) | `g99-proto-1` | Key Visual / Score Result (`wMD` = `cand - retail` RGB) | Classification |
|---|---|---|---|---|---|
| **Placement Sync Seed (`srand(aiSeed ^ grassID)`)** (`s_g99_placement_weye`) | `retail_chunk` | `vib_run_8` (`vib_chunk`) | — | **`416/416` chunks, `9,847/9,847` blades match (`0.000000u` XYZ err)**; `f02030 MAE=1.23`, `f02520 MAE=1.42` | **PRNG Parity (`H-158` only)** |
| **Standalone INI (`HDR=1`, `bUseBlurShader` omitted)** (`s_g99_probes`) | `run_14` | `vib_run_39` | `vib_run_40` | `b121`: Bloom ON unintentionally; `vis=38.09%`, `f02340 wMD=[+36.0,+30.2,+19.4]`.<br>`proto`: Bloom OFF (`RendererInfo.txt`); **`vis=55.11%`**, `f02340 wMD=[+4.2,+2.7,+0.3]`. | **Game Issue (Bug A)** |
| **Opt-in `HDR=1 + bUseBlurShader=1` preserved** (`s_g99_probes`) | — | `vib_run_18` | `vib_run_41` | Both keep intentional Bloom-over-HDR when `[BlurShader] bUseBlurShader=1` is explicitly present. | Intended Behavior Preserved |
| **`Bloom=1 + MSAA=4` (`HDR=0, Shadows=1`)** (`s_g99_grass_parity`) | `run_5` | `vib_run_6` | `vib_run_36` | `b121`: `A=0` resolve darkens frame; `vis=38.58%`, `f03757 wMD=[-12.9,-13.6,-10.2]`.<br>`proto`: **`vis=55.98%`**, `f03757 wMD=[+0.3,+0.1,-0.1]`. | **Game Issue (Bug B)** |
| **`Bloom=1 + MSAA=4` (`s_display_widescreen_msaa_bloom_matrix`)** | `R#7614` | `V#7763` | `vib_run_42` | `b121`: `f01782 wMD=[-11.6,-12.3,-10.7]`, `f02848 wMD=[-11.9,-12.4,-10.8]`.<br>`proto`: **`f01782 wMD=[-0.4,-0.3,-0.3]`**, **`f02848 wMD=[-0.2,-0.2,-0.2]`**. | **Game Issue (Bug B)** |
| **`Bloom=1 + MSAA=0` (`HDR=0`)** (`s_g99_grass_parity`) | `run_7` | `vib_run_8` | `vib_run_38` | `b121` `vis=56.77%`, `proto` `vis=56.78%` (`head=78.33%` identically; zero regression). Note: Retail `MSAA=4` is `+12.7..+18.1` RGB brighter than Retail `MSAA=0`. | Retail Parity (`H-158` only) |
| **QA Default `HDR=1 + MSAA=0` (`bUseBlurShader=0`)** (`s_g99_grass_parity`) | `run_1` / `run_3` | `vib_run_2` / `vib_run_4` | `vib_run_37` | Identical deterministic `head=78.22%`, `vis=56.55%`, `worst=25.93%`; shade/tint match (`H-158` RNG placement noise only). | Retail Parity (`H-158` only) |
| **QA `HDR=1 + MSAA=4` (`bUseBlurShader=0`)** (`s_g99_grass_parity`) | `run_1` (`HDR`) | `vib_run_13` | — | `vib_run_13 - vib_run_2` mean delta `<= 0.09` RGB across tested exterior frames (`f02100`, `f03518`, `f03757`, `f07253`). | Retail Parity |
| **Dense Grass + Shadows + PointLight + Aniso16** (`iMinGrassSize=40`, `bGrassPointLighting=1`) | `run_9` | `vib_run_10` | — | `head=76.04%`, `vis=52.19%`; grass density, `600..1200u` fade (`run_14` vs `vib_run_15`: `head=77.58%`), and torch falloff match Retail. | Retail Parity (`H-158` only) |
| **No Canopy Shadow Pass (`bDoCanopyShadowPass=0`)** (`s_g99_grass_parity`) | `run_11` | `vib_run_12` | — | `head=78.59%`, `vis=57.29%`; canopy shadow darkening under trees (`bDoCanopyShadowPass=1` vs `0`) matches Retail. | Retail Parity |
| **Official `b121` Multi-Cell Sweeps** (`s_cell_tour`, `s_wave3_underwater_stealth_mounted`) | `R#5548`, `R#5507` | `V#7751`, `V#7752` | — | `s_cell_tour` `vis=80.12%` (`f02550`/`f02610`/`f03990` `wMD` `<= 4.8` RGB); `wave3` `vis=88.21%` — PR #82 block offset fixed; residual is `H-158`. | Retail Parity (`H-158` only) |
| **Dynamic Actor Shadows on Grass (`bShadowsOnGrass=1` vs `0`)** (`s_g99_shadow_probe`, 2 PM Gold Coast) | `run_33` | `vib_run_34` (`ON`)<br>`vib_run_35` (`OFF`) | — | Turning `bShadowsOnGrass` `1 -> 0` changes `22,641` pixels (`max_diff=175`, `mean_diff=3.5571`); crisp actor shadow projects across grass blades matching Retail `run_33`. | Retail Parity (`BSSM_GRASS_SIMPLESHADOW`) |

---

### Post-Process Visual Comparison Evidence (`Bug A` & `Bug B`)

#### 1. Bug A — Standalone Launch (`HDR=1`, `[BlurShader] bUseBlurShader` omitted) Before vs After
Shows [`s_g99_probes`](../../../scenarios/scripts/s_g99_probes.txt) (`f02340` Weye fade ring & `f03290` overcast grass) comparing Retail `run_14` (`HDR=1, Bloom=no`), `b121` `vib_run_39` (bloom erroneously active, `+21.8..+36.0` RGB washout), and `g99-proto-1` `vib_run_40` (bloom suppressed to match defaults unless explicitly requested):

![G-99 Bug A Standalone HDR+Bloom Washout Before and After](g99_standalone_hdr_bloom_before_after.png)

#### 2. Bug B — `Bloom=1 + MSAA=4` (`X8R8G8B8 -> A8R8G8B8` Resolve Stale Alpha) Before vs After
Shows [`s_g99_grass_parity`](../../../scenarios/scripts/s_g99_grass_parity.txt) (`f03518`, `f03757`) and `s_display_widescreen_msaa_bloom_matrix` (`f01782`) comparing Retail (`run_5`, `R#7614`), `b121` (`vib_run_6`, `V#7763` missing `+0.20` exterior bloom lift due to `A=0` resolve), and `g99-proto-1` (`vib_run_36`, `vib_run_42`):

![G-99 Bug B Bloom MSAA4 Darkening Before and After](g99_bloom_msaa4_before_after.png)

#### 3. QA-Normalized `HDR` (`bUseBlurShader=0` Injected): Shading, Cutout & Torch Lighting Match (`H-158` RNG Residual)
Under QA's INI normalization ([`sandbox.py`](../../../src/vibqa/sandbox.py#L357-L364)), sunlit grass tint, blade geometry/alpha-test thickness (`f02100`, `f02541`), and night torch `bGrassPointLighting=1` falloff (`f03740`) match Retail, leaving only `H-158` `rand()` clump coordinate variance (see Part I):

![G-99 QA Normalized Shading and H-158 Placement Parity](g99_qa_normalized_h158_parity.png)

#### 4. Dynamic Actor Shadows on Grass (`bShadowsOnGrass=1` vs `0`) Parity
Gold Coast sunlit open plains ([`s_g99_shadow_probe`](../../../scenarios/scripts/s_g99_shadow_probe.txt), 2 PM, guard + 3rd-person player): both Retail `run_33` and `viblivion` `b121` `vib_run_34` project crisp actor shadows onto grass blades via `BSSM_GRASS_SIMPLESHADOW` (`22,641` pixels modulated vs `bShadowsOnGrass=0` `vib_run_35`):

![G-99 Actor Shadows on Grass Retail and b121 Parity](g99_grass_shadows_parity.png)

---

### Standalone `Oblivion64.exe` Reproduction Steps (`Bug A` & `Bug B`)

*(No `vibqa`, shim, or Retail binary required; reproduces directly with standalone `Oblivion64.exe` from a fresh INI / new game. Note that grass placement itself cannot be reproduced as a static divergence from Retail because Retail also varies its clumps on every fresh launch — see Part I.)*

#### Repro A — Standalone Washed-Out HDR+Bloom Default
1. Ensure user `Documents\My Games\Oblivion\Oblivion.ini` is freshly generated (or matches `Oblivion_default.ini`: `[BlurShaderHDR] bDoHighDynamicRange=1`, no `bUseBlurShader=` entry under `[BlurShader]`).
2. Launch `Oblivion64.exe`, start a new game or load any exterior save, open console (`~`) and teleport outdoors:
   `coc WeyeExterior` -> `set gamehour to 13` -> `fw 00038EEE 1` -> `~`.
3. **Observed on `b121` (`58815c5`):** Grass slopes, terrain, and sky show an overly bright, washed-out glow; `RendererInfo.txt` shows both `High dynamic range : yes` and `Bloom lighting : yes`. Opening Video Settings and toggling Bloom off restores normal HDR contrast.

#### Repro B — `Bloom + 4x AA` Darkening
1. Launch `Oblivion64.exe`, open **Options -> Video**, set **HDR = Off**, **Bloom = On**, **Anti-Aliasing = 4x** (`iMultiSample=4`, `bDoHighDynamicRange=0`, `bUseBlurShader=1`).
2. Enter an exterior sunlit grass view (`coc OldBridgeExterior` -> `set gamehour to 12` -> `fw 00038EEE 1`).
3. **Observed on `b121` (`58815c5`):** Changing Anti-Aliasing between `Off` (`MSAA=0`) and `4x` (`MSAA=4`) leaves scene brightness almost identical (both dark/flat), whereas Retail `1.2.0416` displays a noticeably brighter `+13..+18` RGB exterior bloom lift at `4x` AA.

---

### Proposed C++ Fix & Prototype Verification (`g99-proto-1` for `Bug A` & `Bug B`)

Full patch saved at [`proposed_fix.diff`](proposed_fix.diff) across 5 files (verified in isolated detached worktree on `58815c5`, `build_x64.py --link` exited `0`, `audit_viblivion_exe` PE audit `ok: True`):

1. **`src/TESShared/Renderer.cpp` (`Renderer::Init` ~1401):** When `BSShaderManager::bHDR && Renderer::GetUseBlurShader()`, check `[BlurShader] bUseBlurShader` in `SettingT<INISettingCollection>::stCollection.pSettingFile`; if missing/empty, set `Renderer::bUseBlurShader.uValue.b = false;` (matching UI *"Defaults"* while preserving explicit `bUseBlurShader=1` opt-in and live Video Menu toggles).
2. **`src/RHI/Vulkan/VkDevice.cpp` (`W_Clear` ~1387):** Clear alpha to `1.0f` when `m_apRT[i]->m_pStorage->fmt->swizzle.a == VK_COMPONENT_SWIZZLE_ONE` (`X8` formats).
3. **`src/RHI/Vulkan/VkDevice.h` & `src/RHI/Vulkan/VkDraw.cpp`:** Add lazy dynamic-rendering alpha-fill pass (`EnsureAlphaOnePass` / `DestroyAlphaOnePass` / `FillRectAlphaOne` writing `VK_COLOR_COMPONENT_A_BIT = 1.0f` over destination `RECT`), and check `swizzle.a == VK_COMPONENT_SWIZZLE_ONE` for `bNoDstAlpha`.
4. **`src/RHI/Vulkan/VkResources.cpp` (`W_StretchRect` ~1355–1450):** When `s->m_pStorage->fmt->swizzle.a == VK_COMPONENT_SWIZZLE_ONE && d->m_pStorage->fmt->swizzle.a == VK_COMPONENT_SWIZZLE_IDENTITY`, restore opaque `1.0` alpha on `pDst` across `vkCmdResolveImage`, `vkCmdCopyImage`, and `vkCmdBlitImage`.

#### Before vs After Verification Numbers (`E:\ViblivionQA\scratch\g99\proto_verification.json`)

| Scenario / Metric | Before (`b121` `58815c5`) | After (`g99-proto-1`) |
|---|---|---|
| **`s_g99_probes` Standalone Omitted Key (`HDR=1`) vs `run_14`** | `vib_run_39`: `Bloom lighting : yes`<br>`head=68.68%`, `vis=38.09%`, `worst=22.33%`<br>`f02340 wMD=[+36.0, +30.2, +19.4]`<br>`f03290 wMD=[+21.8, +26.3, +17.6]` | `vib_run_40`: `Bloom lighting : no`<br>**`head=77.52%`**, **`vis=55.11%`**, **`worst=35.96%`**<br>`f02340 wMD=[+4.2, +2.7, +0.3]`<br>`f03290 wMD=[+4.7, +4.2, +1.9]` |
| **`s_g99_grass_parity` `Bloom=1, MSAA=4` vs `run_5`** | `vib_run_6`: `head=69.23%`, `vis=38.58%`, `worst=17.58%`<br>`f03518 wMD=[-12.1, -14.1, -12.7]`<br>`f03757 wMD=[-12.9, -13.6, -10.2]`<br>`f07253 wMD=[-21.1, -21.6, -15.3]` | `vib_run_36`: **`head=77.93%`**, **`vis=55.98%`**, **`worst=24.67%`**<br>`f03518 wMD=[+1.2, +1.3, +0.6]`<br>`f03757 wMD=[+0.3, +0.1, -0.1]`<br>`f07253 wMD=[-7.1, -3.0, -2.1]` |
| **`s_display_widescreen_msaa_bloom_matrix` vs `R#7614`** | `V#7763`: `f01782 wMAE=[12.0, 12.8, 11.0]` (`wMD=[-11.6, -12.3, -10.7]`)<br>`f02848 wMAE=[12.3, 13.1, 11.2]` (`wMD=[-11.9, -12.4, -10.8]`) | `vib_run_42`: **`f01782 wMAE=[2.6, 2.1, 1.8]`** (`wMD=[-0.4, -0.3, -0.3]`)<br>**`f02848 wMAE=[1.5, 1.3, 1.1]`** (`wMD=[-0.2, -0.2, -0.2]`) |
| **Regression: `HDR=1 + MSAA=0` vs `run_1`** | `vib_run_2`: `head=78.22%`, `vis=56.55%` | `vib_run_37`: **`head=78.22%`, `vis=56.55%`** |
| **Regression: `Bloom=1 + MSAA=0` vs `run_7`** | `vib_run_8`: `head=78.33%`, `vis=56.77%` | `vib_run_38`: **`head=78.33%`, `vis=56.78%`** |
| **Opt-in `HDR=1 + bUseBlurShader=1`** | `vib_run_18` (`Bloom=yes`) | `vib_run_41`: `Bloom lighting : yes` |

---

## Supporting Artifacts

- Placement & seeding probe script: [`s_g99_placement_weye.txt`](../../../scenarios/scripts/s_g99_placement_weye.txt)
- Rendering & shader probes: [`s_g99_grass_parity.txt`](../../../scenarios/scripts/s_g99_grass_parity.txt), [`s_g99_probes.txt`](../../../scenarios/scripts/s_g99_probes.txt), [`s_g99_shadow_probe.txt`](../../../scenarios/scripts/s_g99_shadow_probe.txt), [`s_g99_shadow_sunlit.txt`](../../../scenarios/scripts/s_g99_shadow_sunlit.txt)
- Prototype C++ diff (Bug A & Bug B): [`proposed_fix.diff`](proposed_fix.diff)
- References: [PR #82](https://github.com/new-coke/viblivion/pull/82) (`8a476f2`), [`G-113`](../G-113/README.md), [`G-73`](../G-73/README.md), [`G-39`](../G-39/README.md), [`H-158`](../H-158/README.md)

---

## Independent Verifier Notes (Gemini 4 Carbon — `Bug A` & `Bug B`)

1. **Confirmed live in user's local `Documents\My Games\Oblivion\Oblivion.ini` (read-only check):**
   - The local profile INI currently contains `bDoHighDynamicRange=1`, `bUseBlurShader=1`, and `iMultiSample=4`.
   - Because Retail `Oblivion.exe` initializes `Renderer::bUseBlurShader` to `true` when omitted from `Oblivion_default.ini`, ignores it at runtime under `!BSShaderManager::bHDR`, and **persists `bUseBlurShader=1` to `Oblivion.ini` on exit**, **any existing vanilla `Oblivion.ini` already has `bUseBlurShader=1` written on disk alongside `bDoHighDynamicRange=1`**.
   - **Important fix refinement for Bug A:** Checking only whether `bUseBlurShader` is absent via `GetPrivateProfileStringA` (as in `proposed_fix.diff`) fixes a never-saved `Oblivion_default.ini` but **does not fix existing vanilla `Oblivion.ini` files** where Retail (or an earlier `Oblivion64.exe` session) already wrote `bUseBlurShader=1`. Upstream fix options: either restore mutual exclusion (`!BSShaderManager::bHDR`) unless a dedicated port INI setting (e.g. `bBlurWithHDR:BlurShader=1`) opts into stacked HDR+Bloom, or reset `bUseBlurShader=0` during one-time port INI migration when `bDoHighDynamicRange=1`.
2. **Bug B (`X8R8G8B8 -> A8R8G8B8` `W_StretchRect` opaque alpha) optimization note:**
   - In addition to `W_Clear` clearing `swizzle.a == VK_COMPONENT_SWIZZLE_ONE` targets to `alpha = 1.0f`, stripping `VK_COLOR_COMPONENT_A_BIT` from `colorWriteMask` in `VkDraw.cpp` whenever `bNoDstAlpha` (`swizzle.a == VK_COMPONENT_SWIZZLE_ONE`) is true prevents any draw call from overwriting `X8R8G8B8` alpha with `< 1.0f` in the first place (avoiding extra post-resolve render passes on cleared `X8R8G8B8` targets).
