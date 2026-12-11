# G-28 and G-31 hand-off: scene-scaled render targets missed by two textures

> **Outcome:** handed off 2026-12-08. G-31 merged upstream as [PR #94](https://github.com/new-coke/viblivion/pull/94) (`4db9a5b`); G-28 open as [PR #93](https://github.com/new-coke/viblivion/pull/93).


**Status:** found by reading the code (a high-resolution source audit). **Not reproduced.** There are no screenshots, no runs and no standalone repro yet. Before a PR, reproduce each one and capture screenshot evidence.
**Domain:** Game Issue. Modernization: `iSceneScale` / `bAdaptiveResolution` / high resolution.
**Still on `main`:** both code paths are unchanged on `origin/main` `3ece977` (checked 2026-12-08).

## Background
viblivion renders the scene into targets sized by `FpsUnlock::SceneTargetSize()`, which applies `iSceneScale` (in `[Display]`) and adaptive resolution. Most scene-space textures use it. These two don't, so they stay at the full backbuffer size while the scene they pair with is scaled.

## G-28: refraction normals texture ignores the scene scale
- **Code:** `src/BSShader/BSTextureManager.cpp` on `main`:
  - `TEX_MAIN_IMAGESPACE` (`case 4`, around line 495) calls `FpsUnlock::SceneTargetSize(*apuiWidth, *apuiHeight)`.
  - `TEX_REFRACTION_NORMALS` (`case 20`, around line 585) uses the unscaled backbuffer size.
  - The refraction pass is `BSShaderAccumulator.cpp:2236-2255`, and the shader `RefractionShader.cpp:94-127`.
- **Expected symptom (not observed yet):** refraction effects (Chameleon, Invisibility, Oblivion gate refraction) go wrong when `iSceneScale < 100` or `bAdaptiveResolution = 1`.
  - With MSAA off: the refraction depth / occlusion is wrong.
  - With MSAA on: the refracted silhouette shrinks or shifts toward the top-left, by the scale ratio.
- **Likely fix:** size `case 20` with `SceneTargetSize` as `case 4` does, and check every consumer samples it in scene-target UV space. PR #54 (merged, `fix/hdr-bloom-blur-scaling`) did the same for the HDR blur chain in the same file, so it is the pattern to follow.

## G-31: water reflection texture ignores the scene scale and resolution changes
- **Code:** `src/TESShared/TESWater.cpp` on `main`, `TESWaterSystem::RenderWaterGroupStencil`, around lines 1235-1249.
  - `spReflectionTexture` is borrowed at the unscaled `pScreen->GetWidth(0) x GetHeight(0)`.
  - It is borrowed only inside `if (spCamera == 0)` / `if (!spReflectionTexture)`.
  - It is returned at lines 827-835 and 2000-2003.
- **Expected symptom (not observed yet):**
  - Water reflections are misaligned or mis-scaled at high resolution with `iSceneScale < 100`.
  - After a live resolution change, the reflection keeps its old size until the texture is released.
- **Likely fix:** borrow the reflection target at `SceneTargetSize`, and drop / re-borrow it when the scene target size changes.

## How the harness can reproduce them
Resolution and scaling are set per scenario in `scenarios/index.json`:
- **`ini_overrides`** apply to both engines, e.g. `"Display:iSize W=3840"`, `"Display:iSize H=2160"`.
- **`viblivion_ini_overrides`** apply to viblivion only (Retail has no `iSceneScale`), e.g. `"Display:iSceneScale=75"`.
- **Example to copy:** `s_display_widescreen_msaa_bloom_matrix` runs at 1280x720. It is the only scenario that changes resolution today; none runs at 2K/4K or with `iSceneScale`.

**Suggested approach** (unverified):
- Pair two scenario entries that differ only in `iSceneScale` (100 vs 75), at the same output resolution, and compare viblivion with itself. That isolates the scale bug without needing Retail.
- Then compare `iSceneScale=100` against Retail at the same resolution, to confirm the base case matches.
- **G-28 scene:** something refracted in front of geometry, e.g. a Chameleon / Invisibility actor in view.
- **G-31 scene:** a lake view with weather and GameHour pinned. `coc ICTalosBridge03`, as in `s_water_swim_horse`, gives a lake.

**Watch for at high resolution** (untested):
- the shot list's 255-character INI cap (H-87);
- whether the HUD masks and exemptions (`hud_template.py`, `exemptions.py`) scale to sizes other than 640x480.

Tracker rows: G-28 and G-31 in [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md). The coverage note is H-26.
