# ~~G-27 (`P1`/`P2`): Multi-Mip Gamepad Glyph `iTexMipMapSkip` Guard, `D32FS8`/`D16S8` Depth Readback & `.ess` `ExtraDataList` Save Padding~~

| Field | Value |
|---|---|
| **ID** | `G-27` |
| **Domain** | Hidden Game Issue |
| **Category / Title** | UI Glyph Mip-Skip, Depth Readback & `.ess` ExtraData Padding |
| **Status** | ~~**MERGED ON `main` (PR #43 (`bfd7323`), PR #45 (`d36981d`), PR #52 (`1bebe6c`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Split cleanly by subsystem: multi-mip glyph `g_iTexMipMapSkip = 0` guard (`TileImage.cpp` in PR #45), `D32_SFLOAT_S8_UINT`/`D16_UNORM_S8_UINT` depth readback (`VkResources.cpp` in PR #43), and `XLOC`/`XESP` zero-init (`ExtraDataList.cpp` in PR #52)

## Evidence & References

[PR #43](https://github.com/new-coke/viblivion/pull/43), [PR #45](https://github.com/new-coke/viblivion/pull/45), [PR #52](https://github.com/new-coke/viblivion/pull/52)

## Detailed Notes (Section B2 — Newly Surfaced Hidden Bugs (`G-25`..`G-27`, Found by Upgraded `vibqa audit-x64` v2 — PRs Opened Upstream))

### G-27 (`P1`/`P2`): Multi-Mip Gamepad Glyph `iTexMipMapSkip` Guard, `D32FS8`/`D16S8` Depth Readback & `.ess` `ExtraDataList` Save Padding
- **Domain & Classification:** **Hidden Game Issue** (`viblivion`) — *UI Mip-Skip + Vulkan Depth Readback + `.ess` Determinism*
- **Status:** **OPEN UPSTREAM — Split Across [PR #43](https://github.com/new-coke/viblivion/pull/43), [PR #45](https://github.com/new-coke/viblivion/pull/45), [PR #52](https://github.com/new-coke/viblivion/pull/52) (`b27`/`b28` Verified)**
- **Root Cause & Fix:** Surfaced by upgraded `audit-x64` v2 detectors: (1) `TileImage::AddToTesTextures` (`TileImage.cpp:116-119`, in **PR #45**) temporarily zeroes `g_iTexMipMapSkip` around multi-mip gamepad glyph loads (`Textures\Menus\Buttons\...`) so Medium/Small `Texture Size` never downscales prompt icons; (2) `VkResources.cpp:671, 1567-1622` (in **PR #43**) extends `W_ReadbackSub`/`W_SaveSurfaceToFile` to support `VK_FORMAT_D32_SFLOAT_S8_UINT` and `VK_FORMAT_D16_UNORM_S8_UINT`; (3) `ExtraDataList.cpp:1685-1829` (in **PR #52**) zero-initializes `REFR_LOCK` (`XLOC`) / `EnableStateParentFileData` (`XESP`) tail padding before `.ess` `Save()`.
- **Standalone In-Game Reproduction (`Oblivion64.exe` on `main` `f3128e1`):** Set `Options -> Video -> Texture Size = Small/Medium` with gamepad glyphs active, capture depth surface on AMD/MoltenVK `D32_SFLOAT_S8_UINT`, or save a cell with `XLOC`/`XESP` extras into `.ess` (writes uninitialized tail bytes).

---
