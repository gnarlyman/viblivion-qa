# G-28 (`P1`): Refraction Normal Target Ignores `iSceneScale` / Adaptive Resolution (`BSTextureManager` + `BSShaderAccumulator`)

| Field | Value |
|---|---|
| **ID** | `G-28` |
| **Domain** | Game Issue |
| **Category / Title** | Modernization / Refraction vs `iSceneScale` (`BSTextureManager`) |
| **Status** | **OPEN UPSTREAM — [PR #93](https://github.com/new-coke/viblivion/pull/93)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`TEX_REFRACTION_NORMALS` (`case 20`) allocates unscaled backbuffer dimensions while `TEX_MAIN_IMAGESPACE` (`case 4`) uses `FpsUnlock::SceneTargetSize`, breaking Chameleon/Invisibility/Gate refraction depth occlusion (MSAA Off) or shrinking/offsetting the refraction silhouette toward top-left (MSAA On) when `iSceneScale < 100` or `bAdaptiveResolution = 1`

## Evidence & References

[BSTextureManager.cpp:460-470,550-555](https://github.com/new-coke/viblivion/blob/main/src/BSShader/BSTextureManager.cpp#L550), [BSShaderAccumulator.cpp:2236-2255](https://github.com/new-coke/viblivion/blob/main/src/BSShader/BSShaderAccumulator.cpp#L2236), [RefractionShader.cpp:94-127](https://github.com/new-coke/viblivion/blob/main/src/BSShader/RefractionShader.cpp#L94)

## Detailed Notes (Section B2b — Open Newly Triaged High-Resolution & Scaling Issues (`G-28`..`G-31`))

### G-28 (`P1`): Refraction Normal Target Ignores `iSceneScale` / Adaptive Resolution (`BSTextureManager` + `BSShaderAccumulator`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Modernization / Rendering, Refraction & Resolution Scaling (`TES4_FPS_UNLOCK`)*
- **Status:** **OPEN (Triaged — High-Res Audit)**
- **Root Cause (`file:line`):**
  - [BSTextureManager.cpp:460-470](https://github.com/new-coke/viblivion/blob/main/src/BSShader/BSTextureManager.cpp#L460-L470) sizes `TEX_MAIN_IMAGESPACE` (`case 4`) via `FpsUnlock::SceneTargetSize(*apuiWidth, *apuiHeight)`, yet [BSTextureManager.cpp:550-555](https://github.com/new-coke/viblivion/blob/main/src/BSShader/BSTextureManager.cpp#L550-L555) keeps `TEX_REFRACTION_NORMALS` (`case 20`) at unscaled backbuffer dimensions (`GetDefaultRenderTargetGroup()->GetWidth(0) x GetHeight(0)`).
  - **Practical in-game impact (`iSceneScale < 100` or `bAdaptiveResolution=1`, standard for 4K/Switch):** With MSAA Off, [BSShaderAccumulator.cpp:2236-2255](https://github.com/new-coke/viblivion/blob/main/src/BSShader/BSShaderAccumulator.cpp#L2236-L2255) renders full-resolution refraction normals against depth only written into the scaled top-left `SceneTargetSize` region (breaking depth occlusion so invisible creatures/gates bleed through foreground walls). With MSAA On, [Main.cpp:3140-3148](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Misc/Main.cpp#L3140-L3148) shrinks the camera viewport to the top-left scaled corner, drawing normals into that corner while [RefractionShader.cpp:94-127](https://github.com/new-coke/viblivion/blob/main/src/BSShader/RefractionShader.cpp#L94-L127) (`g_bBlurP20Flag`) samples full `[0..1]`, visibly shrinking and offsetting Chameleon/Invisibility silhouettes toward the top-left corner of the screen.
- **Standalone In-Game Reproduction (`Oblivion64.exe` on `main` `de4912a`):**
  1. Set `iSceneScale=75` under `[Display]` in `Oblivion.ini` (test both `iMultiSamples=0` and `iMultiSamples=4`) at `1080p` or `4K`, and load any save.
  2. Equip/cast Chameleon or approach an Oblivion Gate / refractive effect behind cover -> refraction outline shrinks/shifts top-left (`MSAA 4x`) or depth-occludes incorrectly (`MSAA 0x`).

## Hand-off brief

[`handoff_G-28_G-31.md`](handoff_G-28_G-31.md): code-audit findings for G-28 and G-31 and how to run the harness at other resolutions.
