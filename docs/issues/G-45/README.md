# ~~G-45: Rendering / Vulkan / Shader — `ToggleLiteBrite` Draws Geometry Textured and Lit; Retail Draws It Black (`s_render_debug_cmds`)~~

| Field | Value |
|---|---|
| **ID** | `G-45` |
| **Domain** | Game Issue (candidate) |
| **Category / Title** | Rendering / Vulkan / Shader — `ToggleLiteBrite` Draws Geometry Textured and Lit; Retail Draws It Black (`s_render_debug_cmds`) |
| **Status** | ~~**NON-ISSUE (game) → Harness H-141 (Retail stand-in leaves the game thread at x87 53-bit precision)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w15, screenshots checked: at `f3662` (`tlb` on) Retail draws the Weye house, distant land and gauntlet solid black; viblivion (`V#2880` b53, b37) draws them normally textured and lit. R–V mean diff 9.6–9.9 vs 0.5 V–V; scene match 75.4%. Relevant source: `ShadowSceneNode.cpp:604-608` sets `iEnabledPasses = 4` (glow only) under lite-brite; `ShadowLightShader.cpp:4290` white light slot; `BSShaderPPLightingProperty_Passes_2x.cpp:451-457` builds the pass list from those flags — viblivion appears to still render the base/light passes. Retail stand-in d3d9 not ruled out. No upstream PR mentions LiteBrite. Idea: `s_litebrite_matrix`. **Root cause (worker, cdb and constant dumps):** the title was wrong. f3662 is the `sky_leaves_lod_grass_off` shot; the LiteBrite shot f3969 matches (diff 1.55), and the LiteBrite code path is the same on both engines (17 of 17 flag reads: `0xB42E86`, handler `0x5081B0`). The black comes from `ToggleSky` + `ToggleLODLand` (leave-one-out probes). `Sky.cpp:1192-1197` / Retail `0x5421F9`–`0x54224B` computes fog near = `near - (near - 10) * ratio`. In 32-bit floats (viblivion SSE2, x87 24-bit) that is exactly 10240, so the fog range is 0 and there is no fog. At x87 53-bit it is 10240.000977, so the range is −0.000977, and every lit vertex shader fogs near geometry fully to the black fog colour. Measured on Retail `c23`: (10240, −0.000977) with the stock stand-in, and (10240, 0) with a 24-bit stand-in. See H-141. **Fix verified (H-141 stand-in):** R5339/R5486 vs V5451/V5497, `s_render_debug_cmds` f3662 77.3% → 97.9%; the new golden draws the house and land textured like viblivion.
