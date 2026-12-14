# G-100: Self-Shadows On Cause Jarring, Constantly Shifting Blocky Shadows and Banding on Faces Even at High Shadow Filtering

| Field | Value |
|---|---|
| **ID** | `G-100` |
| **Domain** | Original Oblivion 2006 Shader/Shadow Pipeline Defect (Exposed by `viblivion` `1024` Default; Zero Vulkan Regression vs Retail `1.2.0416`) |
| **Category / Title** | Rendering / Shader (`SIMPLESHADOW`) — Blocky/Banded Shifting Actor Self-Shadows on Faces |
| **Status** | **FORK PR OPEN — [`gnarlyman/viblivion#10`](https://github.com/gnarlyman/viblivion/pull/10) (`v5` Fix Verified Across All 8 Validation Cases at [`proto2_v5.patch`](proto2_v5.patch))** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |
| **Tested Baseline** | `origin/main` (`build_id=121`, `58815c59445ecd0ca50d7ee4e776aa3d25ad02a8`, includes [PR #81](https://github.com/new-coke/viblivion/pull/81) & [PR #88](https://github.com/new-coke/viblivion/pull/88)) vs Retail `1.2.0416` (`Oblivion.unpacked.exe`) |
| **Guarding Scenarios** | `s_g100_face_shadows` ([script](../../../scenarios/scripts/s_g100_face_shadows.txt)) \| [`g100_face_shadows_repro.txt`](g100_face_shadows_repro.txt) (`@repro` via [PR #104](https://github.com/new-coke/viblivion/pull/104)) |

---

## Executive Verdict

1. **Is `viblivion` genuinely broken relative to Retail `1.2.0416`?**
   **No — at matched INI settings, `viblivion` reproduces Retail `1.2.0416` identically (`99.12%`–`99.31%` visual pixel parity across `256..2048`, `iShadowFilter=0..2`, and `bAllow30Shaders=0/1`).** The Vulkan RHI depth bias, half-pixel handling, `R32F` shadow target, and sampler states are faithful to D3D9.
   - **Why it is far more conspicuous in `viblivion`:** `viblivion` changed the default `iShadowMapResolution` from Retail 1.2's `256` ([`Renderer.cpp:2048`](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Renderer.cpp#L2048)) to **`1024`** ([`VideoMenu.cpp:1767`](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Interface/Menus/VideoMenu.cpp#L1767)), alongside crisp native high-DPI presentation. Paradoxically, because Retail's `SIMPLESHADOW` pixel shaders hardcode fixed-UV PCF offsets tuned for `256×256` maps, raising `iShadowMapResolution` from `256` → `1024` → `2048` → `4096` turns a soft low-res blur into **thin, crisp, discrete zebra contour stripes** across curved faces!
2. **Is it a modern GPU performance limit?**
   **No — it is 100% a shader math + shadow-camera bug, not a hardware performance limit.** Uncapped `1280×720` frame-time benchmarks on an RTX 4090 measure **`1.957 ms` (`510.9 FPS`)** with `bActorSelfShadowing=0`, **`1.912 ms` (`523.1 FPS`)** at `1024 / Filter=2`, and **`1.896 ms` (`527.5 FPS`)** even at **`4096 / Filter=2`** (variance well within `~0.05 ms` noise). Even `4096×4096` is essentially free on modern desktop GPUs, yet visually looks **worse** (more sharply etched contour stripes) with the vanilla shaders.
3. **Why [PR #81](https://github.com/new-coke/viblivion/pull/81) & [PR #88](https://github.com/new-coke/viblivion/pull/88) didn't fix G-100:**
   Both PRs fix *camera-space* `D3DRS_DEPTHBIAS` on the `BSSM_2x_SIMPLESHADOW` receiver geometry pass (`0.0f` for [GH-#31](../GH-31/README.md) eyeball pull-through; `-2.0f / 16777215.0f` + `-1.0f` slope bias for [G-97](../G-97/README.md) clip-plane Z-fighting in [`ShadowLightShader.cpp:5040-5046`](https://github.com/new-coke/viblivion/blob/main/src/BSShader/ShadowLightShader.cpp#L5040-L5046)). Neither touches the *light-space* shadow-map depth lookup, PCF tap geometry, normalization divisor, or animated bounding-box camera jitter inside [`RenderFrustumDepthMap`](https://github.com/new-coke/viblivion/blob/main/src/BSShader/ShadowSceneLight.cpp#L810) and `SLS2076..2081.pso` / `SM3023.pso`.
4. **Can it be genuinely fixed?**
   **Yes.** `Proto-2 v3` eliminated the horizontal zebra stripes, and after user motion review of forehead undulation on [`gnarlyman/viblivion#10`](https://github.com/gnarlyman/viblivion/pull/10), **`Proto-2 v4`** ([`proto2_v4.patch`](proto2_v4.patch)) resolves the remaining coarse whole-body texel crawl ("sausage lobes") and grazing skull polygon facets by supersampling the actor frustum shadow map (`4×` up to `4096×4096` when `bActorSelfShadowing=1`), exposing `4096` in `VideoMenu`, clamping runtime pool resizes cleanly, and reconstructing screen-space receiver-plane depth slopes with a continuous `softBand` fallback across `SLS2058..2061`, `SLS2076..2081`, `SM3023`, and `SM3026/3027`.

---

## 1. Retail `1.2.0416` vs `viblivion` (`build_id=121`) Live Motion Parity

Captured live on unhelmeted NPC **Tertullian Verus (`0001D20A`)** on sunny Talos Bridge (`Clear` `00038EEE`, `gamehour=15.2`, `SetRestrained 1` so breathing/blinking/head-tracking/lip-sync stay active — **no `tai`**) via `s_g100_face_shadows` (`640×480` locked 60 Hz across standing + active `DialogueMenu`):

| Config (`Res / Filter / SM3`) | Retail Run | `viblivion` Run | Headline Match | Visual Match | Worst Frame | Visual Result |
|---|---|---|---|---|---|---|
| `256 / Filter=0 / SM3=0` *(Retail default)* | `run_9` | `vib_run_10` | `99.56%` | `99.12%` | `96.36%` | Identical stepped 256px edges & blocks |
| `1024 / Filter=0 / SM3=0` | `run_11` | `vib_run_12` | `99.66%` | `99.31%` | `96.58%` | Identical sharp bangs tendrils & hard chin step |
| `1024 / Filter=2 / SM3=0` *(`viblivion` default + High)* | `run_7` | `vib_run_8` | `99.56%` | `99.13%` | `96.66%` | Identical multi-band zebra contour stripes across brow/nose/cheek |
| `2048 / Filter=2 / SM3=0` | `run_13` | `vib_run_14` | `99.63%` | `99.26%` | `96.69%` | Identical sharper, thinner contour zebra stripes |
| `1024 / Filter=2 / SM3=1` | `run_15` | `vib_run_16` | `99.63%` | `99.27%` | `96.66%` | Identical — skin forces SM2 (`SLS2080`) even when SM3=1 |

![Retail 1.2.0416 vs viblivion b121 5-Way Parity](g100_retail_vs_viblivion_5way.png)

![Retail 1.2.0416 vs viblivion b121 Dialogue Motion](g100_retail_vs_viblivion_dialogue.gif)

---

## 2. Shadow Options Sweep & Performance Benchmark

Tested across **19 visual configurations** (`800×600`, live `@repro` motion) and **9 uncapped performance runs** (`1280×720`, `iPresentInterval=0`, `iMaxFPS=0`, RTX 4090, `RenderPath: BSSM_SV_2_A`, `Shader Package: 13`) on `build_id=121` + PR `#104`:

### Why Higher Shadow Options Fail (or Make Banding Worse)

![Shadow Resolution vs Filter Matrix on Baseline b121](g100_options_res_x_filter.png)

- **`iShadowFilter = 0` (`SLS2076`):** Uses 2 taps (`center` + `(+0.01, +0.01)/r0.w`) combined with **`add_sat`** (logical OR: lit if *either* tap is lit), creating razor-sharp single-step cutouts without gray contour stripes, while erasing thin hair shadows as resolution rises.
- **`iShadowFilter = 1` (`SLS2078`):** Sums 5 taps (`center` + 4 inner diagonals `(±0.01, ±0.01)/r0.w`) and multiplies by **`0.25`** (`1/4` instead of `1/5`), yielding 4 hard quantized shade steps (`0, 0.25, 0.50, 0.75, 1.0`). At `2048px`, `±0.01/r0.w` spans `±3.23` texels cleanly outside curved eye/brow regions, producing thick discrete rings.
- **`iShadowFilter = 2` (`SLS2080`):** Sums 9 taps (`center` + 4 inner `(±0.01, ±0.01)/r0.w` + 4 outer `(±0.02, ±0.02)/r0.w`) and multiplies by **`0.142857`** (`1/7` instead of `1/9`). At `256px`, those taps sit `0.40` and `0.81` texels apart (within bilinear blur). At **`1024px` / `2048px` / `4096px`**, the same hardcoded UV offsets spread **`3.2` / `6.5` / `12.9` texels apart**! Each tap reads a crisp sharp silhouette line, turning the penumbra into **7 concentric, crisp zebra contour bands** across the forehead, nose, cheek, and jaw.
- **Other Options Tested (`1024 / Filter=2`):**
  - `bAllow30Shaders=1`: Identical (`BSShaderPPLightingProperty.cpp:874` routes `"skin"` to SM2 shader path `0xE` regardless, and modern GPUs auto-select `b30Shaders=true` via `ShaderBuffer.cpp:255` / `BSShader.cpp:1055` anyway).
  - `Bloom` (`bDoHighDynamicRange=0`, `bUseBlurShader=1`): Stripes remain identically sharp (slightly more visible without HDR cheek highlight clipping).
  - `iMultiSample=4` (`4x MSAA`): Identical stripes (MSAA smooths geometry silhouettes, not fragment shadow-map lookups).
  - `VideoMenu` UI cap (`VideoMenu.cpp:913`): UI cycles `{256, 512, 1024, 2048}`; setting `4096` manually in `Oblivion.ini` works at engine level (`Renderer.cpp:1417`) and produces even sharper contour bands.
  - `bActorSelfShadowing=0`: Removes all banding by disabling actor self-shadows completely (also removing bangs/nose cast shadows).

### Uncapped Frame-Time Scaling (`1280×720`, Steady-State Portrait Tail)

| Configuration | Tail Median (ms) | Tail Median FPS | Tail Mean (ms) | Tail p95 (ms) |
|---|---|---|---|---|
| `bActorSelfShadowing=0` | `1.957 ms` | `510.9 FPS` | `2.142 ms` | `2.519 ms` |
| `256 × 256 / Filter=0` | `1.992 ms` | `502.1 FPS` | `2.216 ms` | `2.692 ms` |
| `256 × 256 / Filter=2` | `1.916 ms` | `521.9 FPS` | `2.159 ms` | `2.715 ms` |
| `512 × 512 / Filter=2` | `1.886 ms` | `530.3 FPS` | `2.147 ms` | `2.685 ms` |
| `1024 × 1024 / Filter=0` | `1.925 ms` | `519.5 FPS` | `2.174 ms` | `2.713 ms` |
| `1024 × 1024 / Filter=2` *(Baseline)* | `1.912 ms` | `523.1 FPS` | `2.145 ms` | `2.615 ms` |
| `2048 × 2048 / Filter=2` | `1.915 ms` | `522.3 FPS` | `2.168 ms` | `2.750 ms` |
| `4096 × 4096 / Filter=0` | `1.916 ms` | `521.9 FPS` | `2.181 ms` | `2.718 ms` |
| `4096 × 4096 / Filter=2` | `1.896 ms` | `527.5 FPS` | `2.134 ms` | `2.636 ms` |
| **`Proto-2 v3` (`1024 / Filter=2`)** | **`1.877 ms`** | **`532.7 FPS`** | **`2.110 ms`** | **`2.702 ms`** |
| **`Proto-2 v3` (`2048 / Filter=2`)** | **`1.833 ms`** | **`545.6 FPS`** | **`2.383 ms`** | **`5.196 ms`** |

---

## 3. Exact 5-Part Technical Root Cause

Disassembly of `Oblivion/Data/Shaders/shaderpackage013.sdp` / `019.sdp` and inspection of `ShadowSceneLight` / `ShadowLightShader` reveal five compounding defects in Oblivion's original pipeline:

1. **Resolution-Decoupled Fixed-UV PCF Offsets (`SLS2076..2081.pso`, `SM3023.pso`):**
   Receiver shaders compute `r0.w = 15.0 * (1.0 - sqrt(clamp(dist / (0.5 * LightPos.w), 0, 1)))` (`≈ 6.34` at normal actor shadow distance `160u`, `LightPos.w ≈ 960`) and sample hardcoded UV offsets `±0.01 / r0.w` (`≈ ±0.00158` UV) and `±0.02 / r0.w` (`≈ ±0.00315` UV) **without dividing by texture resolution**. Calibrated for `256px` (`0.40` & `0.81` texels), those same offsets span **`3.23` / `6.46` / `12.9` texels** at `1024` / `2048` / `4096` in a sparse X-cross (`9` taps total on `Filter=2`), creating isolated sharp shadow contours instead of a filter kernel.
2. **Broken Normalization Divisors (`1/7` for `9` taps, `1/4` for `5` taps, `add_sat` for `2` taps):**
   - `SLS2080.pso` / `SLS2081.pso` (`Filter=2`): sums `9` binary depth comparisons and multiplies by `c3.z = 0.142857149` (`1/7`), clamping `7..9` lit taps to `1.0` and creating 7 coarse luminance steps.
   - `SLS2078.pso` (`Filter=1`): sums `5` taps and multiplies by `c1.w = 0.25` (`1/4`).
   - `SM3023.pso` (SM3 armor/static path): sums `17` taps (`* 0.0666666701 = 1/15`) with huge bias `c1.x = -0.00390625` (`20×` larger than SM2).
3. **Pre-Comparison Hardware `D3DTEXF_LINEAR` Filtering on `D3DFMT_R32F` ([`ShadowLightShader.cpp:3460`](https://github.com/new-coke/viblivion/blob/main/src/BSShader/ShadowLightShader.cpp#L3460), [`BSTextureManager.cpp:97`](https://github.com/new-coke/viblivion/blob/main/src/BSShader/BSTextureManager.cpp#L97), [`VkFormats.cpp:44`](https://github.com/new-coke/viblivion/blob/main/src/RHI/Vulkan/VkFormats.cpp#L44)):**
   `s6` binds `D3DTEXF_LINEAR` (`VK_FILTER_LINEAR`) to the `R32F` shadow map (`g_uiShadowMapD3DFormat = 114`). Sampling hardware bilinearly interpolates **raw depth floats before** `cmp` thresholding (`dm >= dRecv`), sharpening binary iso-depth contours rather than softening coverage, and pulling `1.0` background depth inward along face/hair silhouettes.
4. **Flat Single-Depth Bias & Caster/Receiver Depth Convention Mismatch (`SLS2058..2061.pso`, `SLS2074.vso`):**
   `BSSM_DEPTHMAP` casters write linear color depth `t1.z / t1.w` (`z_view / fBlended`, no caster slope bias applied to `oC0`), whereas `SLS2074.vso` projects receiver clip depth `(z_view * fBlended - fBlended) / (fBlended - 1)` (`~ -0.00087` shift at `160u`) and tests all wide X-cross neighbor taps (up to `~6 mm` away across curved facial geometry) against the center pixel's single flat depth minus fixed `c1.x = -0.000195312503`, creating curved self-occlusion bands on brows, cheeks, and nose bridges.
5. **Unstabilized Per-Frame Animated Bounding-Box Frustum ([`ShadowSceneLight.cpp:833-859`](https://github.com/new-coke/viblivion/blob/main/src/BSShader/ShadowSceneLight.cpp#L833-L859)):**
   While [`ComputeWeightedShadowLight`](https://github.com/new-coke/viblivion/blob/main/src/BSShader/ShadowSceneLight.cpp#L1340-L1447) positions the shadow light using the actor's animation-invariant `BSBound`, `RenderFrustumDepthMap` ignores it and recalculates `kDir`, `kPos`, and `fAngle` (`FOV`) every frame from `spShadowScene->GetWorldBound()` (which shifts and expands continuously with skeletal breathing/idle/lip-sync). This continuously rescales and pans the shadow map relative to the face, making blocky texels and contour bands crawl and shimmer in motion.

---

## 4. Prototype Remediation Verification (`Proto-2 v3`, Isolated Worktree)

Prototyped cleanly in an isolated detached worktree (`wt_g100` from `58815c5` + PR `#104`) across two files:
- **`src/BSShader/ShadowSceneLight.cpp` (`RenderFrustumDepthMap`):** Stabilized `kTargetCenter` (`pShadowRoot->GetWorldTranslate() + pBound->GetCenter()`) and `fRadius` (`max(extents) * 1.12f * scale`) using the actor's non-deforming `BSBound` when `!bShadowSpotlight && bCastShadow`, eliminating per-frame breathing/idle frustum drift. *(Note: an earlier `v2` prototype also snapped `kCamPos` against world origin `(0,0,0)` via `kCamPos * kRight`, which amplified floating-point rotation jitter at world coordinate `~63,500` into `3.24` (`6.13%`) idle flicker at `256px`; removing world-origin snapping in `v3` restored `0.45%–0.50%` idle quietness across all resolutions.)*
- **`src/RHI/Vulkan/VkResources.cpp` (`PatchSimpleShadowGlsl`):** Applied to `SIMPLESHADOW` caster (`SLS2058..2061`) & receiver (`SLS2076..2081` + both `ps_2_x` & `ps_3_0` `SM3023`) shaders (`0` shader compile failures across all runs):
  - **Caster:** Smooth texel-space slope bias `d += clamp((|dFdx(d)| + |dFdy(d)|) * 0.75, 0.0, 0.0050)` directly on `R32F` color depth (avoids receiver per-triangle `dFdx/dFdy` polygon faceting on low-poly faces, and avoids starving `256px` slope coverage).
  - **Receiver:** True post-compare `2×2` bilinear PCF via `texelFetch` (`g100_bilinear_pcf`), texel-scaled `baseBias = 0.00022 + 0.08 / texSize.x`, resolution-scaled filter radius `rTex = clamp(texSize.x * 0.0018, 1.0, 4.5) / texSize`, and clean normalized filtering (`1×` bilinear PCF at `Filter=0`, `5`-tap diamond at `Filter=1`, `16`-tap Gaussian-weighted Poisson disk at `Filter=2`).

### Before vs After Motion & Sweep Results

![Baseline b121 vs Proto-2 v3 Live Motion (Idle + Yaw, 1024/Filter=2)](g100_before_vs_after_motion.gif)

![Baseline b121 vs Proto-2 v3 Dialogue Speaking Motion (1024/Filter=2)](g100_before_vs_after_dialogue.gif)

![Baseline b121 vs Proto-2 v3 Options Sweep (256..4096 & Bloom)](g100_before_vs_after_sweep.png)

| Mode (`@repro` 24 frames / Dialogue 24 frames) | Baseline `b121` (`idle_mean`, `>15%` / `yaw_mean`, `>15%`) | `Proto-2 v3` (`idle_mean`, `>15%` / `yaw_mean`, `>15%`) | Visual Outcome |
|---|---|---|---|
| `256 / Filter=0` | `0.61`, `0.55%` / `6.10`, `10.76%` | `0.60`, `0.45%` / `6.03`, `11.59%` | Clean crisp edge, zero cheek acne |
| `256 / Filter=2` | `0.60`, `0.54%` / `5.94`, `11.67%` | `0.61`, `0.46%` / `5.81`, `11.01%` | Soft smooth penumbra, zero blocks |
| `1024 / Filter=0` | `0.58`, `0.53%` / `5.69`, `10.00%` | `0.64`, `0.50%` / `5.77`, `10.75%` | Crisp bangs tendrils, no bands |
| `1024 / Filter=1` | `0.56`, `0.62%` / `5.61`, `10.38%` | `0.52`, `0.28%` / `5.53`, `10.16%` | Smooth penumbra, zero rings |
| `1024 / Filter=2` | `1.78`, `2.85%`* / `5.56`, `10.17%` | `1.72`, `2.80%`* / `5.50`, `10.07%` | **Zero zebra stripes; steady idle steps `0.21..0.37`** |
| `2048 / Filter=2` | `0.54`, `0.32%` / `5.55`, `10.12%` | `0.50`, `0.26%` / `5.45`, `9.79%` | Silky smooth penumbra, zero stripes |
| `4096 / Filter=2` | `2.74`, `4.21%` / `5.58`, `10.18%` | `0.58`, `0.35%` / `5.49`, `9.87%` | Ultra-clean, zero flicker |
| `Dialogue (1024 / f=2)` | `mean=1.00`, `>15=0.73%` | `mean=0.91`, `>15=0.65%` | Preserved hair/nose shadows, zero cheek/forehead bands |

*\*In the `1024 / f=2` runs (`b121` & `v3`), Tertullian executed one spontaneous Radiant AI idle head-turn-back during frames `m03..m06` (`~6.9` delta across those 2 steps); stationary idle steps `m06..m11` measured `0.21..0.37`.*

### Regression Verification ([GH-#31](../GH-31/README.md) & [G-97 / PR #88](../G-97/README.md))

![Zero Regressions on GH-#31 and G-97 (PR #88)](g100_regressions_31_88.png)

- **`s_pr81_icmarket_flicker` (`vib_run_20` vs `vib_run_24`):** `MAE=0.06–0.07`, `RMSE=0.43–0.46`, `>15=0.00%` across `f01600, f01630, f01660` — zero clip-plane Z-fighting regression.
- **`s_self_shadow_bias` (`weather_sync=True`, `vib_run_25` vs `vib_run_26`):** `MAE=0.70` (`>15=1.33%–2.02%`) at `f01887` / `f02317` (differences at `f02827` / `f03457` reflect stochastic Chorrol Guard dialogue lines and eye-blinks); visual inspection confirms zero #31 eyeball pull-through and actually removes the vertical G-100 helmet-shadow stripe on the guard's cheek.

*(Upstream implementation note: if brought upstream to `new-coke/viblivion`, note that `ShadowSceneLight.cpp` `BSBound` stabilization is portable across all backends, while shader replacement should cleanly preserve Vanilla fidelity behind an option or apply only when actor shadow quality enhancement is desired, since Retail `1.2.0416` itself renders the original zebra bands.)*

---

## 4b. Forehead Undulation Root Cause & `Proto-2 v4` Fix (`640×480` Verified)

Following review of `PR #10 (v3)`'s right-panel motion (`g100_before_vs_after_motion.gif`, `Yaw m12..m23`), zoomed forehead frame analysis exposed two distinct mechanisms driving the remaining undulating shadow movement on bare forehead skin and fine bangs in `v3`:

1. **Coarse Whole-Body Texel Density + Sub-Texel Hair Crawl ("Sausage Lobes"):**
   At default `iShadowMapResolution=1024`, Oblivion projects the single frustum depth map across the entire actor `BSBound` (`~150` world units), leaving only `~35 × 12` shadow texels across the entire forehead (`1` texel `≈ 8–12 px` in portrait view). Thin diagonal bangs (`0001D20A`, `~1.5` texels wide at `1024`) pop discrete grid cells during yaw turns, and `v3`'s `1.84`-texel Poisson filter blurs those popping cells into pulsing sausage-like waves. At `4096×4096` (already measured at `1.896 ms` / `527.5 FPS` uncapped at `1280×720`), `16×` shadow-map area gives sub-centimeter facial texels and completely eliminates bang crawl.
2. **Grazing Forehead Receiver Slope Error (`rTex > 0.75 × slope`) & Binary Terminator Cliffs:**
   Testing all `16` PCF taps (up to `rTex + 0.5 ≈ 5.3` texels away at `4096`) against a single flat `dRecv` causes tilted forehead polygons (`~45°–80°` to `ComputeWeightedShadowLight`'s `z ≥ 0.75` shadow light) to falsely self-occlude uphill taps, while a binary `dm >= recvDepth` step across low-poly skull curvature creases (`N_geom · L_shadow` crossing `0`) etches shifting polygonal edges across lit skin.

### Changes in `Proto-2 v4` ([`proto2_v4.patch`](proto2_v4.patch))

Applied cleanly over `origin/main` (`8a54bb3`) across 6 files (`0` lint problems under `toolchain/tools/lint.py --base 8a54bb3`, `0` unresolved symbols, `0` runtime shader compile failures across SM2 and SM3):

- **`src/BSShader/BSTextureManager.h` / `.cpp`:** Added `GetFrustumShadowMapResolution()` (`4×` actor frustum supersampling capped at `4096×4096` when `bActorSelfShadowing` is active: `256→1024`, `512→2048`, `1024/2048/4096→4096`), `GetActiveFrustumShadowResolution()`, `ResetFrustumShadowTargets()`, and matching dimension checks in `GetShadowDepthBuffer()` and `LookupTextureParameters` (`case 23`).
- **`src/Oblivion/Interface/Menus/VideoMenu.cpp`:** Added `4096` to `kauiShadowSteps` (`{256, 512, 1024, 2048, 4096}`).
- **`src/Oblivion/Misc/Main.cpp`:** Updated `DrawWorld_UpdateOffscreenBuffers` and `ApplyVideoSettings` to release active frustum shadow maps (`ReleaseAllShadowMaps()`) and reset targets cleanly whenever `iShadowMapResolution` or `bActorSelfShadowing` changes at runtime.
- **`src/BSShader/ShadowSceneLight.cpp`:** Kept `BSBound` frustum stabilization (`RenderFrustumDepthMap`, `1.12f` extent margin) and preserved vanilla `BSMAX(0.75, kDirection.z)` light elevation in `ComputeWeightedShadowLight` (testing `0.45` shifted `s_pr81_icmarket_flicker` cast wall shadows `MAE=0.30, max=68` without fixing convex skull facets).
- **`src/RHI/Vulkan/VkResources.cpp` (`PatchSimpleShadowGlsl`):**
  - Added SM3 depth-caster support (`SM3026`/`SM3027`, hashes `0x8aecd35ba97cdf80` and `0x3d6fcaa7096926a7`) alongside `SLS2058..2061` with `clamp(slope * 0.45, 0.0, 0.0030)` bias.
  - Reconstructed per-pixel shadow-UV surface depth gradient (`dzDtex` from `dFdx/dFdy` of `centerTex` and `dRecv`, attenuated by `quadQuality = smoothstep(0.03, 0.18, |detT|/areaBound)` and clamped to `maxSlope = 1.00 / texSize.x`) to offset each bilinear tap onto the local tangent plane (`maxPlane = min(0.0030, (rTex + 1.5) * maxSlope)`, `baseBias = 0.00024 + 0.08 / texSize.x`).
  - Added a continuous depth-space transition band (`softBand = 0.0016` via `smoothstep(-softBand, 0.0, dm - recvDepth)`) without piecewise-constant per-triangle modulation, avoiding both polygonal terminator steps and flat-triangle checkerboard artifacts while preserving dark eye/bang/armor shadows (`rTex = clamp(texSize.x * 0.0018, 1.0, 4.8)`).

### 3-Way Live Motion, Forehead Zoom & Settings Sweep (`640×480` Sandbox)

![3-Way Live Motion Comparison: Baseline b121 vs PR #10 v3 vs New Fix v4](g100_v4_3way_motion.gif)

![2x Zoomed Forehead Yaw Comparison and ROI Metrics](g100_v4_forehead_zoom_yaw.png)

![New Fix v4 Settings Sweep: Resolution 256..4096 and Filtering Off/Low/High](g100_v4_settings_sweep.png)

| Build (`640×480`, `1024 / High`) | Bare Forehead MAE vs `Self-Shadow OFF` (`Yaw`) | Dialogue Frame-to-Frame Forehead MAE | Visual Assessment |
|---|---|---|---|
| **Baseline (`main b121`)** | `23.87` | `2.14` | Harsh concentric zebra stripes across forehead, brow, and nose |
| **PR `#10` (`v3`)** | `29.47` | `1.66` | Stripes removed, but coarse `1024` texels + flat depth bias cause undulating bang lobes & forehead facets |
| **New Fix (`v4`)** | **`14.73`** (`-50%` vs `v3`) | **`1.53`** (vs `1.65` Self-OFF ref) | **Crisp hair strands (`1024→4096`), zero sausage lobes, smooth bare forehead across Idle, Yaw & Dialogue** |

### `v4` Regression & Multi-Shader Checks (`640×480` Sandbox)

- **`s_pr81_icmarket_flicker` (`Baseline b121` vs `v4`, `1024 / High`):** `MAE = 0.04` (`max = 22..35`) across `f01600, f01630, f01660` — vanilla cast shadow geometry/direction preserved and zero Z-fighting regression.
- **`s_self_shadow_bias` (`--weather-sync`, `Baseline b121` vs `v4`, `1024 / High`):** `MAE = 0.39` (`f01887`), `1.55` (`f02317`), `1.53` (`f02827`), `6.34` (`f03457`, Chorrol dialogue variation + background wolf) — zero `#31` eyeball pull-through and cleaner Chorrol Guard cheek helmet shadow.
- **Full-Body Exterior (`Tertullian`) & Armored NPC (`Chorrol Guard 000C536B`) (`SM2` & `SM3`):** Both `bAllow30Shaders=0` and `bAllow30Shaders=1` render cleanly with zero weapon/limb frustum clipping and zero shader compile errors across `256..4096` and `Filter = Off (0), Low (1), High (2)`.

---

## 4c. `Proto-2 v5` Architectural Hardening & Full 8-Case Validation (`640×480` Sandbox)

Following an architectural review of `v4`, **`Proto-2 v5`** ([`proto2_v5.patch`](proto2_v5.patch)) resolves all six structural issues identified in `v4` (`0` lint problems, `10,978/10,978` shaders compiled, `0` runtime shader/prewarm/Vulkan errors across `51` isolated validation runs):

1. **`[CRITICAL-1]` Two-Tier Close/Standard Shadow Pool & Zero-VRAM-Leak Lifecycle (`BSTextureManager`, `ShadowSceneNode`, `Main.cpp`):**
   - Keeps the standard frustum shadow pool at `usShadowMapResolution` (`256..4096`) and introduces a dedicated close-actor pool (`<= 2` nearest casters within `550u`, `610u` hysteresis) supersampled `4×` capped at `4096×4096`.
   - `SetCloseFrustumShadowTextureCount`, `RebindStandardFrustumDepthBuffers`, and `FreeUnusedSized` actively reclaim oversized `R32F` / `D32F` shadow buffers whenever close actors leave range, resolution changes, or actor/self shadows are disabled live.
2. **`[CRITICAL-2]` Exact `.pso` Name + Base DXSO Hash Classification (`DxsoTranslator`, `BSShader.cpp`):**
   - `ClassifyVanillaShadowPso` requires exact `.pso` basename + base DXSO hash match and injects an explicit `D3DSIO_COMMENT ('VSHD', role)` tag before `OpEnd`, completely excluding `SLS2062.pso` (`TESWater` `WATERDEPTH`, which collided with `0x2804b015de96783c` in `v4`).
   - Extends `textureGather` PCF filtering to grass shadow receivers (`GRASS2006..2008.pso`) and preserves pipeline prewarm manifests via `vanillaGlslHash` (`altHash`).
3. **`[HIGH-1]` World-Space Linear Receiver Depth (`dRecv = kClip.w * invSpan`):**
   - Replaces `v4`'s world-scale-blind `softBand = 0.0016` (`~3.9 cm` on humans, `~10–15 cm` on large creatures) with world-unit bias (`0.42 * invSpan + 0.16 * invTex.x`, `~6.5 mm`) and `softBand` (`0.65 * invSpan + 0.18 * invTex.x`, `~9.9 mm`), restoring crisp upper-forehead hair-bang shadows and grounded hoof/paw/ragdoll contact.
4. **`[HIGH-2]` 3D Euclidean `BSBound` Diagonal, Asymmetric `4.0u` High-Water Frustum & 1-Texel White Border Guard (`ShadowSceneLight.cpp`):**
   - Computes `fBoxDiag = NiSqrt(ex^2 + ey^2 + ez^2) * scale` with a `4.0u`-quantized high-water radius envelope (`1.06×` expand / `0.80×` after `1.5s` relax) and a `[1, 1, W-1, H-1]` scissor white-border guard so drawn 2H weapons, beast-race tails, quadrupeds, and prone ragdolls never clip or smear dark streaks onto terrain.
5. **`[MEDIUM-1]` Dynamic `SM3023` `iShadowFilter` (`0/1/2`) Selection (`Lighting30Shader.cpp`):**
   - Passes `iShadowFilter + 1` via `pPSConstant[7].r` so `SM3023.pso` cleanly steps across `1`-tap bilinear (`Off`), `5`-tap diamond (`Low`), and `16`-tap Poisson (`High`).
6. **Mod-Safety Escape Hatch (`Display:bEnhancedActorShadows`, default `1`):**
   - Automatically falls back to vanilla when a mod replaces any of the 16 shadow `.pso` programs, and allows users to force vanilla behavior via `bEnhancedActorShadows=0`.

### 8-Case `v5` Validation Summary (`E:\ViblivionQA\scratch\g100_v5\neon_val\NEON_VALIDATION_REPORT.md`)

| Case | Scenario & Target | Result & Key Metrics | Visual Evidence |
|---|---|---|---|
| **1. Head-Yaw, Dialogue & `5×3` Sweep** | Tertullian Verus (`0001D20A`), `158°..198°..158°` (`GameHour 10.0`), `DialogueMenu`, `256..4096` × `Filter 0..2` | **PASS** — Zero zebra striping/crawl; restores upper-forehead hair-bang contrast (`Bang p90 darkening`: **`55.64` on `v5` vs `19.27` on `v4`**, `2.89×` richer); clean `15/15` settings sweep | [`g100_v5_before_vs_after_head_yaw.gif`](g100_v5_before_vs_after_head_yaw.gif) \| [`g100_v5_main_vs_v4_vs_v5_head_yaw.gif`](g100_v5_main_vs_v4_vs_v5_head_yaw.gif) \| [`g100_v5_forehead_zoom_strip.png`](g100_v5_forehead_zoom_strip.png) \| [`g100_v5_settings_sweep.png`](g100_v5_settings_sweep.png) |
| **2. `TESWater` `SLS2062.pso` Non-Collision** | Lake Rumare shoreline depth + `s_water_swim_horse` (`main` vs `v4` vs `v5`) | **PASS** — `v4` perturbed `6,448 px` (`MAE=0.0144, max=4`); **`v5` matches `main` bit-for-bit (`MAE=0.0000, max=0, 0 px`)** | [`g100_v5_water_depth_sls2062.png`](g100_v5_water_depth_sls2062.png) |
| **3. Grass Shadows (`GRASS2006..2008.pso`)** | Sunlit Weye tall grass (`bShadowsOnGrass=1`, `Filter 0/1/2`) | **PASS** — Clean `textureGather` PCF across `Off/Low/High`, eliminating `v4` unpatched grass stepping | [`g100_v5_grass_shadows_compare.png`](g100_v5_grass_shadows_compare.png) |
| **4. Large Creatures & Quadrupeds** | Pixel-aligned `White Horse (0004E28E)`, `Minotaur (00009D6F)`, `Brown Bear (000CA003)`, `Bay Horse (0000CF22)` | **PASS** — Grounded `< 2 cm` hoof/paw contact (removes `v4` peter-panning) & unclipped 3D diagonal bounds | [`g100_v5_creatures_contact_and_bounds.png`](g100_v5_creatures_contact_and_bounds.png) |
| **5. 2H Claymore, Ragdoll, Tail & Border Guard** | Drawn Daedric Claymore (`00035E78`), prone ragdoll (`0001D20A`), Argonian tail (`000280C9`) | **PASS** — Zero frustum clipping, zero dark border streaks; restores prone ragdoll & tail contact shadows washed out in `v4` | [`g100_v5_weapons_tails_ragdoll.png`](g100_v5_weapons_tails_ragdoll.png) |
| **6. `SM3023` Filter (`0/1/2`) + `GH-#31` & `PR #88`** | Chorrol Guard (`000C536B`, `3.0 Shaders: yes`), `s_self_shadow_bias`, `s_pr81_icmarket_flicker` | **PASS** — `SM3023` steps across `f=0/1/2` (`max=49..106`, `143..524 px>5`); `0` `#31` eyeball pull-through (`MAE=0.11–0.21`); `PR #88` `MAE=0.050–0.053` (`0` Z-fighting) | [`g100_v5_sm3_filter_and_regressions.png`](g100_v5_sm3_filter_and_regressions.png) |
| **7. 10-Actor Tiering & Zero-VRAM-Leak** | `10` actors (`256..4096`) + solo live disable (`10 -> 0`) GPU VRAM telemetry (`v4` vs `v5`) | **PASS** — Bg `#3..#10` step cleanly across `256..4096`; Peak GPU Dedicated **`526.7 MB` vs `v4`'s `993.5 MB` (`-466.8 MB` / `-47.0%`)**; Post-disable **`298.7 MB` (`-228.0 MB` freed live)** vs `v4`'s **`481.5 MB`**; VMA `heap0(dev)` **`376.1 MB` (`264 MB` freed)** vs `v4`'s **`844.1 MB` (`0 MB` freed)** | [`g100_v5_multi_actor_and_vram.png`](g100_v5_multi_actor_and_vram.png) |
| **8. Mod-Safety INI Fallback & Log Audit** | `Display:bEnhancedActorShadows=0` + all `51` `v5` `RHI.log` files | **PASS** — `bEnhancedActorShadows=0` matches `main (b121)` (`mean yaw MAE=0.107`, vanilla zebra shaders restored); **`0` shader, prewarm, or Vulkan errors across `51/51` runs** | Verified on `vib_run_74` & `case8_metrics.json` |

![v5 Before vs After Head Yaw (main b121 vs PR #10 v5)](g100_v5_before_vs_after_head_yaw.gif)

![v5 3-Way Head Yaw Comparison (main b121 vs v4 vs v5)](g100_v5_main_vs_v4_vs_v5_head_yaw.gif)

![v5 3x Forehead Zoom Strip across 40-deg Yaw](g100_v5_forehead_zoom_strip.png)

![v5 5x3 Settings Sweep (256..4096 x Off/Low/High)](g100_v5_settings_sweep.png)

![v5 Case 2 TESWater SLS2062.pso Non-Collision](g100_v5_water_depth_sls2062.png)

![v5 Case 3 Grass Shadows (GRASS2006..2008.pso)](g100_v5_grass_shadows_compare.png)

![v5 Case 4 Large Creatures & Quadrupeds Contact and Bounds](g100_v5_creatures_contact_and_bounds.png)

![v5 Case 5 Drawn 2H Claymore, Horizontal Ragdoll, & Argonian Tail](g100_v5_weapons_tails_ragdoll.png)

![v5 Case 6 SM3023 iShadowFilter 0/1/2 and GH-#31 / PR #88 Regressions](g100_v5_sm3_filter_and_regressions.png)

![v5 Case 7 10-Actor Distance-Tiering & Live GPU VRAM Telemetry](g100_v5_multi_actor_and_vram.png)

---

## 5. Standalone In-Game Reproduction Steps (`Oblivion64.exe` Only)

### Method A: Deterministic `@repro` Script (with [PR #104](https://github.com/new-coke/viblivion/pull/104))
1. Launch `Oblivion64.exe` with default `iShadowMapResolution=1024`, `bActorSelfShadowing=1`, and set **Shadow Filtering** to **High** (`iShadowFilter=2`). Load any save.
2. Open the console (`` ` ``) and paste [`g100_face_shadows_repro.txt`](g100_face_shadows_repro.txt) (or copy it beside `Oblivion64.exe` and run `repro g100_face_shadows_repro.txt`).
3. Watch Tertullian Verus (`0001D20A`) side-lit on Talos Bridge across live breathing/blinking (`m00..m11`) and smooth yaw turns across the shadow terminator (`m12..m23`) — concentric zebra contour bands visibly shift and step across his brow, nose bridge, and cheek. Teardown automatically restores your save and INI settings.

### Method B: Manual Console Steps (Plain `Oblivion64.exe` / Retail `Oblivion.exe`)
1. Launch `Oblivion64.exe` with `bActorSelfShadowing=1`, `iShadowMapResolution=1024`, `iShadowFilter=2` (Video Options → Self Shadows: On, Shadow Filtering: High). Load any save.
2. Open the console (`` ` ``) and run:
   ```text
   player.PositionWorld 6200 63424 1030 0 Tamriel
   fw 00038EEE 1
   set gamehour to 15.2
   prid 0001D20A
   moveto player 0 110 0
   SetAngle Z 180
   fov 42
   ```
3. Close the console (do **not** use `tai`). Initiate dialogue with Tertullian Verus or slowly sidestep / pan the camera around his side-lit face: distinct curved contour bands of light/shadow and blocky forehead/cheek edges crawl and jump across his facial geometry as his head moves.
