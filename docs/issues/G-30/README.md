# G-30 (`P2`): Non-HDR Bloom (`BlurShader_P20`) & Hit-Blur (`GethitShader`) Stay Hardcoded at `256x256` at 2K/4K

| Field | Value |
|---|---|
| **ID** | `G-30` |
| **Domain** | Game Issue |
| **Category / Title** | Modernization / High-Res Non-HDR `BlurShader_P20` & `GethitShader` |
| **Status** | **OPEN (Triaged — High-Res Audit)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`case 15..19` remain hardcoded to `g_uiBlurTexSize = 256` / `128` with single-pass non-anisotropic downsampling (`15:1` decimation at 4K `3840x2160`; active alongside HDR under `TES4_FPS_UNLOCK`), causing specular firefly aliasing in Bloom mode and coarse/blocky combat hit-stagger blur at 2K/4K

## Evidence & References

[BSTextureManager.cpp:530-549](https://github.com/new-coke/viblivion/blob/main/src/BSShader/BSTextureManager.cpp#L530), [BlurShader_P20.cpp:257-320](https://github.com/new-coke/viblivion/blob/main/src/BSShader/BlurShader_P20.cpp#L257), [GethitShader.cpp:313-384](https://github.com/new-coke/viblivion/blob/main/src/BSShader/GethitShader.cpp#L313), [Renderer.cpp:1406](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Renderer.cpp#L1406)

## Detailed Notes (Section B2b — Open Newly Triaged High-Resolution & Scaling Issues (`G-28`..`G-31`))

### G-30 (`P2`): Non-HDR Bloom (`BlurShader_P20`) & Hit-Blur (`GethitShader`) Stay Hardcoded at `256x256` at 2K/4K
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Modernization / High-Res Post-Processing (`BSTextureManager` + `BlurShader_P20` + `GethitShader`)*
- **Status:** **OPEN (Triaged — High-Res Audit)**
- **Root Cause (`file:line`):**
  - [BSTextureManager.cpp:530-549](https://github.com/new-coke/viblivion/blob/main/src/BSShader/BSTextureManager.cpp#L530-L549) (`case 15..19`) leaves `TEX_BLUR_BUFFER`, `TEX_BLUR20_BUFFER`, and `TEX_GETHIT_BUFFER` fixed at `g_uiBlurTexSize = 256` (`BlurShader.cpp:1239`) with single-pass non-anisotropic downsampling in [BlurShader_P20.cpp:257-320](https://github.com/new-coke/viblivion/blob/main/src/BSShader/BlurShader_P20.cpp#L257-L320) and [GethitShader.cpp:313-384](https://github.com/new-coke/viblivion/blob/main/src/BSShader/GethitShader.cpp#L313-L384) (`ContrastShrink`/`Blur` fixed at `128x128`).
  - Under `TES4_FPS_UNLOCK`, [Renderer.cpp:1406](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Renderer.cpp#L1406) also enables `bBlurShader` alongside HDR. At `4K` (`3840x2160`), `256x256` performs **`15:1` horizontal / `8.44:1` vertical single-tap decimation**, causing specular/bright-edge shimmer when Bloom is active and blocky/under-scaled radial blur when taking hits or blocking.
- **Standalone In-Game Reproduction (`Oblivion64.exe` on `main` `de4912a`):**
  1. Launch `Oblivion64.exe` at `3840x2160` (`bUseBlurShader=1, bDoHighDynamicRange=0` or alongside HDR) and walk in sunlight/combat (`GethitShader` trigger).
  2. Observe shimmering bloom edges on fine geometry and coarse `256x256` hit-flash blur across the 4K image.
