# Night-Eye and scaled-scene image-space passes lose anti-aliasing

**Classification:** Game Issue (`viblivion`) / Rendering — ImageSpace MSAA & SceneScale
**Upstream Issue:** [new-coke/viblivion#177](https://github.com/new-coke/viblivion/issues/177)
**Found:** 2026-12-28 (upstream report on Switch; reproduced on Build #399 `qa-live-rc5`, Vulkan 1280x720, `iMultiSample=4`, `iSceneScale=75`).

## Root Causes

1. **Unscaled 8-bit `TEX_IMAGESPACE_SWAP` (`src/BSShader/BSTextureManager.cpp`):**
   - `LookupTextureParameters` `case 3` (`TEX_IMAGESPACE_SWAP`) was left at full backbuffer dimensions (`W x H`) and hardcoded `*apuiFormat = 0` (`X8R8G8B8`), unlike `case 4` (`TEX_MAIN_IMAGESPACE`) and `case 20` (`TEX_REFRACTION_NORMALS`) which use `FpsUnlock::SceneTargetSize` (and `bHDR ? 0x71 : 0` on `case 4`).
   - On Switch (`iSceneScale=75`, `bAdaptiveResolution=1` default) or PC with resolution scaling below 100%, whenever `NighteyeShader` (`0x12`) runs before Bloom or HDR without `pFsr`, it upscales `pTarget (Ws x Hs)` into `TEX_IMAGESPACE_SWAP (W x H)` using `FILTER_NEAREST`, baking 3-pixel staircase jaggies into `1280x720` before downstream shaders run (`V#15458`: `zero_dx` jumped `0.1472 -> 0.2416`, `zero_dy` `0.1069 -> 0.2167`).
   - With HDR enabled, `*apuiFormat = 0` (and `CopyShader.cpp:631` `if (pFsr)` borrow of `m_spTexture`) clamps linear FP16 HDR values `> 1.0` to 8-bit before `HDRShader` tone-maps.

2. **`FILTER_NEAREST` and `0.5 / uiSrcW` half-texel shift when upscaling directly:**
   - `NighteyeShader`, `CopyShader` (mode 0), `HDRShader` (`aspPasses[9]` stage 1), `RefractionShader` (stage 0), and `GethitShader` (`spPass[0]` stage 0) hardcode `FILTER_NEAREST` and `0.5f / uiSrcW` (and `BlurShader_P20` final composite uses `0.5f / uiSrcW`).
   - Direct scaled upscales (`bFSR=0` on Switch or `iSceneScale < 100` on PC/Linux/macOS) duplicate 320 columns and 176 rows at `960x540 -> 1280x720` (`V#15457`, `V#15459`) and shift UVs top-left by `0.5/W_src - 0.5/W_tgt` (`0.125` texels at 75%).

## Fix

- Scale `TEX_IMAGESPACE_SWAP` via `FpsUnlock::SceneTargetSize` and match `bHDR ? 0x71 : 0` (also precreate via `TEX_IMAGESPACE_SWAP` and match `bHDR ? 0x71 : 0` in `CopyShader.cpp` `if (pFsr)`).
- Add `BSShader::ConfigureImageSpaceUpscale(...)` to switch the source stage to `FILTER_BILERP` and target-centered half-texel offset `(0.5f / uiTgtW) * afRatioX` strictly when upscaling (`uiSrcW < uiTgtW || uiSrcH < uiTgtH`), leaving `100%`-scale behavior bit-exact on `FILTER_NEAREST`.

## Resolution (2026-12-28)

- **Fork PR:** [gnarlyman/viblivion#113](https://github.com/gnarlyman/viblivion/pull/113) (`fix/nighteye-msaa-scenescale`, `b9da461`, labels `standalone,qa-soaking`, `lint` pass).
- **QA Scenario & Assets (`e96a634669348e9154b359c60e0b71f2d01a4ede`):** `scenarios/scripts/s_g211_nighteye_msaa_scale.txt` (`R#15488`, Before `V#15487` `#399` `23.91x`, After `V#15486` `#401` `1.24x`; `qa-live-rc6` `V#15489` Build `#404`), `docs/assets/g211_nighteye_msaa_blink.gif`, `docs/assets/g211_nighteye_msaa_zoom_compare.png`.
- **1280x720 4x MSAA `@repro` (`00047ae0` Eye of Night, `bFSR=0`):**
  - Mode A (Bloom): `V#15472` -> `V#15474`, `col%4` ratio `38.36x -> 1.29x` (matches OFF `1.29x`).
  - Mode B (Direct): `V#15476` -> `V#15477`, `dup_cols 303 -> 0`, `dup_rows 139 -> 0`, `col%4` ratio `275.00x -> 1.27x`.
  - Mode C (HDR): `V#15473` -> `V#15475`, `col%4` ratio `22.13x -> 1.28x`, FP16 highlights kept.
- **100%-scale A/B regressions (Build `#401` vs Retail):** `s_look_around` `98.75%`/`97.60%` (`V#15480` vs `R#15152`), `s_display_widescreen_msaa_bloom_matrix` `99.18%`/`98.42%` (`V#15481` vs `R#5558`, `NEAR_MATCH`), `s_wave3_particles_magic_effects` `89.85%`/`80.38%` (`V#15482` vs `R#5848`).
- **Soaking build:** `qa-live-rc6` (Build `#404`, `integration/qa-live`).
