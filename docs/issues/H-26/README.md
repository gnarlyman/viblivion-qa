# H-26 (`P1`): Default `640x480` QA Blind Spot

| Field | Value |
|---|---|
| **ID** | `H-26` |
| **Domain** | Harness / QA |
| **Category / Title** | Coverage Blind Spot (`640x480` Only) — Missing High-Res, Ultrawide & Scaling Canary Matrix |
| **Status** | **OPEN (`viblivion-qa` only)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Default `vibqa sweep` (`cli.py:698,1702`, `worker.py:103`, `app.py:124`) runs **`66/66` (`63` confirmed) scenarios at `640x480` (`iSceneScale=100`, `iUIScale=100`)** (`s_display_widescreen_msaa_bloom_matrix` `recommended_ini_overrides` / `matrix_variants` aren't auto-run in sweeps), and `FollowsDrawable()` (`Renderer.cpp:656-660`) clamps windowed runs to desktop resolution unless `bFull Screen=1` + `bNativeResolution=0` or a shim `SDL_GetWindowSizeInPixels` override is used. **Plan:** add High-Res / Scaling Canary Matrix covering **`2560x1440`**, **`3840x2160`**, **`3440x1440` (`21:9`)**, **`iSceneScale=75` w/ `MSAA 0x` & `4x`**, and **`iUIScale=150`**

**Correction (2026-12-08):** the harness does support other resolutions. Scenarios set `Display:iSize W/H` in `ini_overrides` (both engines) and viblivion-only keys such as `iSceneScale` in `viblivion_ini_overrides`. Only `s_display_widescreen_msaa_bloom_matrix` (1280x720) uses it, so the remaining gap is scenario coverage (no 2K/4K, `iSceneScale` or `iUIScale` scenario), not a missing harness feature. Not checked: whether the HUD masks and exemptions scale to other sizes.

## Evidence & References

[cli.py:698,1702](../../../src/vibqa/cli.py#L698), [sandbox.py:328-341](../../../src/vibqa/sandbox.py#L328), [scenarios/index.json](../../../scenarios/index.json)

## Detailed Notes (Section D2 — Open Harness / QA / Oracle Items (`H-21`..`H-30`, Strictly in `viblivion-qa`))

- **H-26 (`P1`): Default `640x480` QA Blind Spot — Missing High-Resolution (`2K`/`4K`/`21:9`) & Scaling Canary Matrix (`viblivion-qa` only)** — **OPEN (`viblivion-qa` only)**:
  - **Root Diagnosis ([scenarios/index.json](../../../scenarios/index.json), [cli.py:698,1702](../../../src/vibqa/cli.py#L698), [sandbox.py:328-341](../../../src/vibqa/sandbox.py#L328)):**
    1. Every default runner entry point (`cli.py:698,1702`, `worker.py:103`, `web/app.py:124`, `sandbox.py:328`) defaults to `width=640, height=480, iSceneScale=100, iUIScale=100`. Across all `66` scenarios (`63` confirmed), `65/66` specify zero resolution overrides, and even `s_display_widescreen_msaa_bloom_matrix` (which documents `recommended_ini_overrides` `1280x720` and `matrix_variants` up to `1920x1080`) is not automatically expanded during `vibqa sweep` (`0` sweep coverage above `640x480`).
    2. Consequently, resolution-tier, aspect-ratio, `iSceneScale`, and `iUIScale` regressions (`G-20` `>768p`/`>1440p`/ultrawide/`2x2` luminance bias, `G-28`, `G-29`, `G-30`, `G-31`) go completely undetected by automated sweeps.
    3. Additionally, on `1920x1080` dev/CI monitors, `FollowsDrawable()` ([Renderer.cpp:656-660](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Renderer.cpp#L656-L660)) + `GetDrawableSize()` ([PlatformSDL.cpp:323-331](https://github.com/new-coke/viblivion/blob/main/src/Port/SDL/PlatformSDL.cpp#L323-L331)) clamp windowed runs (`bFull Screen=0`) down to desktop size unless `bFull Screen=1` + `bNativeResolution=0` (or a `vib_sdl2_shim` `SDL_GetWindowSizeInPixels` override for windowed multi-pair parallel runs) is configured.
  - **Planned High-Res / Scaling Canary Matrix (`viblivion-qa`):**
    1. Wire `matrix_variants` / a dedicated `vibqa canary-matrix` (using `bFull Screen=1, bNativeResolution=0` or shim drawable-size virtualization) running key widescreen-safe scenarios (`s_display_widescreen_msaa_bloom_matrix`, interior/exterior HDR, Refraction/Chameleon `s_magic_resist_reflect_chameleon_dispel`, Stats/Debug overlay, and exterior water `s_water_swim_horse`) across **`2560x1440` (`2K`)**, **`3840x2160` (`4K`)**, **`3440x1440` (`21:9`)**, **`iSceneScale=75` with `MSAA 0x` & `4x`**, and **`iUIScale=150`**.
    2. Validate aspect-normalized visual ROI gates and zero RHI/screenshot-dimension mismatches (`Image.size == [iSize W, iSize H]`) cleanly without breaking the fast default `640x480` sweep.
