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
