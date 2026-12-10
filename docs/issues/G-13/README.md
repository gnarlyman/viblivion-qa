# ~~G-13 (`P2`): `VulkanDevice::SetGammaRamp` Empty Stub (`VkDevice.h:496`)~~

| Field | Value |
|---|---|
| **ID** | `G-13` |
| **Domain** | Game Issue |
| **Category / Title** | Rendering / Vulkan Parity (`SetGammaRamp`) |
| **Status** | ~~**MERGED ON `main` (PR #53 (`3af1a55`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Implemented 256x1 `R8G8B8A8_UNORM` gamma LUT composite shader on swapchain present (with identity fast-path + scissored letterbox + MSAA 4x resolvedView cleanup) & CPU LUT remap in `W_SaveSurfaceToFile`; `fGamma` `1.40/1.00/0.60` shifts OS DWM luma `66.41 / 88.82 / 127.03`

## Evidence & References

[PR #53](https://github.com/new-coke/viblivion/pull/53) (`ee8585e`) / [pr_vulkan_gamma_ramp.png](<artifacts_root>/artifacts/solid_5_issues/g13/pr_vulkan_gamma_ramp.png)

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-13 (`P2`): `VulkanDevice::SetGammaRamp` Empty Stub (`VkDevice.h:496`) — Brightness Slider Non-Functional
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Rendering / Vulkan Parity (`RHI/Vulkan`)*
- **Status:** **OPEN UPSTREAM — [PR #53](https://github.com/new-coke/viblivion/pull/53) (`fix/vulkan-gamma-ramp`, `ee8585e` Verified)**
- **Root Cause (`file:line`):**
  - [Main.cpp:3327-3328](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Misc/Main.cpp#L3327-L3328) calls [Renderer::UpdateGamma](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Renderer.cpp#L1083-L1102) whenever `Renderer::bGammaDirty` is set, building a 256-entry `D3DGAMMARAMP` and calling `GetD3DDevice()->SetGammaRamp(0, D3DSGR_CALIBRATE, &kGammaRamp)` (`L1100`). In the Vulkan backend, [VkDevice.h:496](https://github.com/new-coke/viblivion/blob/main/src/RHI/Vulkan/VkDevice.h#L496) defines `void SetGammaRamp(UINT, DWORD, const D3DGAMMARAMP*) override {}` as a no-op stub, so gamma/brightness updates are silently discarded.
- **Standalone In-Game Reproduction (`Oblivion64.exe` only):**
  1. Launch `Oblivion64.exe` (`v0.0.3` / `origin/main` `a290bba`) and load any save (or open `Options -> Video` on the main menu).
  2. Drag the **Brightness** slider from one extreme to the other -> rendered luminance remains unchanged.
- **Local Fix & Verification (`3b5aeef` + `8dae74f`, No PR Opened):** Implemented 256x1 `R8G8B8A8_UNORM` gamma LUT swapchain composite pass (`VkDevice.cpp/h`, `VkDraw.cpp`) plus CPU LUT remap inside `W_SaveSurfaceToFile` (`VkResources.cpp` with `nullptr FormatInfo` in `ResolveForRead`). Verified on `s_strafe` across `fGamma = 0.60 / 1.00 / 1.40` (`V#901..V#903`: mean luminance `78.65 / 40.79 / 23.45` vs Retail default `R#580 = 40.60`; zero overhead at identity `1.00`; [04_g13_gamma_brightness_ramp.png](<artifacts_root>/artifacts/resolution_evidence/04_g13_gamma_brightness_ramp.png)).
