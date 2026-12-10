# ~~G-14 (`P2`): Vulkan Depth-Bias Scaling Bug on `D32_SFLOAT_S8_UINT` (AMD/MoltenVK) & `D16_UNORM_S8_UINT` (`VkDraw.cpp:882-884`)~~

| Field | Value |
|---|---|
| **ID** | `G-14` |
| **Domain** | Game Issue |
| **Category / Title** | Rendering / Vulkan Depth-Bias & `D16S8` (`RHI/Vulkan`) |
| **Status** | ~~**MERGED ON `main` (PR #43 (`bfd7323`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Replaced ternary with `DepthBiasScale()` (`2^16-1` D16/D16S8, `2^23` D32FS8, `2^24-1` D24S8), `HasStencilFormat()`, and `D32_SFLOAT_S8_UINT`/`D16_UNORM_S8_UINT`/`D16_UNORM` readback

## Evidence & References

[PR #43](https://github.com/new-coke/viblivion/pull/43) (`fix/vulkan-depth-bias-formats`) / `V#900` (`61.79%`)

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-14 (`P2`): Vulkan Depth-Bias Scaling Bug on `D32_SFLOAT_S8_UINT` (AMD/MoltenVK) & `D16_UNORM_S8_UINT` (`VkDraw.cpp:882-884`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Rendering / Vulkan Parity & GPU Compatibility (`RHI/Vulkan`)*
- **Status:** **OPEN UPSTREAM — [PR #43](https://github.com/new-coke/viblivion/pull/43) (`fix/vulkan-depth-bias-formats`, `b27`/`b28` Verified)**
- **Root Cause (`file:line`):**
  - [VkInstance.cpp:479-484](https://github.com/new-coke/viblivion/blob/main/src/RHI/Vulkan/VkInstance.cpp#L479-L484) falls back to `VK_FORMAT_D32_SFLOAT_S8_UINT` on GPUs that lack `VK_FORMAT_D24_UNORM_S8_UINT` (including AMD Radeon and Apple/MoltenVK). However, [VkDraw.cpp:882-884](https://github.com/new-coke/viblivion/blob/main/src/RHI/Vulkan/VkDraw.cpp#L882-L884) computes `float fBiasScale = k.dsFormat == VK_FORMAT_D16_UNORM ? 65535.0f : 16777215.0f;`, multiplying `D3DRS_DEPTHBIAS` by `16777215.0f` for `D32_SFLOAT_S8_UINT` (floating-point depth bias in Vulkan expects unscaled/mantissa-step bias, not `2^24 - 1`) and `D16_UNORM_S8_UINT` (which is 16-bit `65535.0f`, not 24-bit).
- **Standalone In-Game Reproduction (`Oblivion64.exe` only):**
  1. Launch `Oblivion64.exe` (`v0.0.3` / `origin/main` `a290bba`) on an AMD GPU or MoltenVK (selecting `VK_FORMAT_D32_SFLOAT_S8_UINT`) and load any save with decals/shadows/planar geometry using `D3DRS_DEPTHBIAS`.
  2. Observe severe depth-bias overshoot (`16777215x` scaling) causing decals/shadows to detach, clip, or disappear.
- **Local Fix & Verification (`6632682`, No PR Opened):** Added uniform `DepthBiasScale()` (`65535.0f` for `D16_UNORM`/`D16_UNORM_S8_UINT`, `8388608.0f` for `D32_SFLOAT_S8_UINT` matching 23-bit significand mantissa step, `16777215.0f` for `D24_UNORM_S8_UINT`) and `HasStencilFormat()` helpers (`VkDevice.h`, `VkDraw.cpp`, `VkPipelines.cpp`), clearing `VK_DEPTH_FORMAT_INCOMPLETE` in `VkDevice.h`/`VkDraw.cpp`/`VkPipelines.cpp` (`3->1`, remaining 1 in `VkResources` depth readback addressed in `G-27` `cfe4a6a`). Also verified `s_combat_formulas_deterministic` `f02208` (`V#900` `61.79%` vs `V#713` `60.21%`) confirming floor blood decal density delta stems from `Actor.cpp:7341` stochastic RNG ([05_g14_depth_bias_and_decal.png](<artifacts_root>/artifacts/resolution_evidence/05_g14_depth_bias_and_decal.png)).
