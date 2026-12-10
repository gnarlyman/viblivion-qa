# ~~G-08 (`P2`): HUD 1-Pixel Top-Edge Clip (`VkDraw.cpp:847-850`, Previously Masked by `hud_subpixel_y_edge`)~~

| Field | Value |
|---|---|
| **ID** | `G-08` |
| **Domain** | Game Issue |
| **Category / Title** | Rendering / Vulkan Viewport & HUD Quad Edge (`RHI/Vulkan`) |
| **Status** | ~~**CLOSED / NON-ISSUE (PR #42 closed — 0 px diff inside guard band)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Moved D3D9 `+0.5f` from `VkViewport` into VS clip space (`rs.vpHalfPixel`); `s_menus_tabs` bottom compass crop `84 px diff>4 -> 0`, `x=639` edge `66 px -> 0` (`s_walk` `V#895`), 63-scenario HUD Track `76.16% -> 81.04%` (`+4.88 pp`)

## Evidence & References

[PR #42](https://github.com/new-coke/viblivion/pull/42) (`fix/vulkan-half-pixel-clip-space`) / `b27` `V#940`, `b23` `V#895`

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-08 (`P2`): HUD 1-Pixel Top-Edge Clip (`VkDraw.cpp:847-850`, Previously Masked by `hud_subpixel_y_edge`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Rendering / Vulkan Viewport & Pre-Transformed Screen Quad Offset (`RHI/Vulkan`)*
- **Status:** **OPEN UPSTREAM — [PR #42](https://github.com/new-coke/viblivion/pull/42) (`fix/vulkan-half-pixel-clip-space`, `b23`/`b27`/`b28` Verified)**
- **Root Cause (`file:line`):**
  - In [VkDraw.cpp:847-850](https://github.com/new-coke/viblivion/blob/main/src/RHI/Vulkan/VkDraw.cpp#L847-L850), `VulkanDevice` applies D3D9's half-pixel offset directly to the Y-inverted Vulkan viewport (`ds.vp.x = (float)m_kViewport.X + 0.5f; ds.vp.y = (float)(m_kViewport.Y + m_kViewport.Height) + 0.5f; ds.vp.height = -(float)m_kViewport.Height;`), while [VkFixedFunction.cpp:589-596](https://github.com/new-coke/viblivion/blob/main/src/RHI/Vulkan/VkFixedFunction.cpp#L589-L596) projects pre-transformed (`D3DFVF_XYZRHW`) vertices via `b.viewportInvScale[1] = -2.0f / h` and `b.viewportInvOffset[1] = 1.0f + 2.0f * float(in.viewport.Y) / h`. Adding `+0.5f` downward onto `ds.vp.y` after inverting viewport height shifts integer-aligned HUD quad edges (`hud_main_menu.xml`, `MenuRoot` depth `+6`) fractionally past integer pixel boundaries, clipping/shifting the top/bottom 1-px border on HUD status bars (`y=431..457`) and compass/weapon borders (`y=459`) — previously masked in QA by `hud_subpixel_y_edge` ([exemptions.json:29-33](../../../scenarios/exemptions.json#L29-L33)); on the `main-f3128e1` (`b16`) 63-scenario sweep, `hud_pixel_gate_passed` succeeded on only **`26 / 702` (`3.7%`)** checked HUD shots (`676` failed).
- **Standalone In-Game Reproduction (`Oblivion64.exe` only):**
  1. Launch `Oblivion64.exe` (`v0.0.3` / `origin/main` `a290bba`) at `640x480` (`iSize W=640`, `iSize H=480`) and load any save into normal gameplay.
  2. Inspect the 1-px top border of the Health/Magicka/Fatigue bars and bottom edge of the compass/equipped icon frames -> 1-px edge clipping/rasterization shift compared to Retail D3D9.
- **Local Fix & Verification (`bddfcc6`, No PR Opened):** Removed `+0.5f` from `VkViewport` (`VkDraw.cpp`) and injected `rs.vpHalfPixel = {+1/vpW, -1/vpH}` into vertex clip space (`DxsoTranslator.cpp`, `VkFixedFunction.cpp`, `VkShaderInterface.h`, `VkDevice.cpp`). On `s_menus_tabs` (`b27` `V#940`), bottom compass edge `diff>4` pixels dropped **`84 -> 0`**; on `s_walk` (`b23` `V#895`), right edge `x=639` dropped **`66 -> 0`**; 63-scenario HUD Track mean parity rose **`76.16% -> 81.04%` (`+4.88 pp`)** ([02_g08_hud_subpixel_zoom.png](<artifacts_root>/artifacts/resolution_evidence/02_g08_hud_subpixel_zoom.png)).
