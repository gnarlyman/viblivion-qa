# ~~G-31 (`P3`): Exterior Water Reflection Target Ignores `iSceneScale` & Skips Live Resolution Updates (`TESWater`)~~

| Field | Value |
|---|---|
| **ID** | `G-31` |
| **Domain** | Game Issue |
| **Category / Title** | Modernization / High-Res Water Reflections (`TESWater`) |
| **Status** | ~~**MERGED ON `main` (PR #94 (`4db9a5b`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`TESWaterSystem::RenderWaterGroupStencil` allocates `spReflectionTexture` at unscaled `pScreen->GetWidth(0) x pScreen->GetHeight(0)` (bypassing `SceneTargetSize` at 4K under `iSceneScale`/`bAdaptiveResolution`) and only inside `if (spCamera == 0)`, keeping stale reflection dimensions on live resolution changes

## Evidence & References

[TESWater.cpp:1235-1249](https://github.com/new-coke/viblivion/blob/main/src/TESShared/TESWater.cpp#L1235)

## Detailed Notes (Section B2b — Open Newly Triaged High-Resolution & Scaling Issues (`G-28`..`G-31`))

### G-31 (`P3`): Exterior Water Reflection Target Ignores `iSceneScale` & Skips Live Resolution Updates (`TESWater`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Modernization / Water Reflections & Scaling (`TES4_FPS_UNLOCK`)*
- **Status:** **OPEN (Triaged — High-Res Audit)**
- **Root Cause (`file:line`):**
  - In [TESWater.cpp:1235-1249](https://github.com/new-coke/viblivion/blob/main/src/TESShared/TESWater.cpp#L1235-L1249), `TESWaterSystem::RenderWaterGroupStencil` upgrades Retail's `256x256` reflection texture under `#ifdef TES4_FPS_UNLOCK` using unscaled `pScreen->GetWidth(0) x pScreen->GetHeight(0)` only inside `if (spCamera == 0)`.
  - When `iSceneScale < 100` or `bAdaptiveResolution = 1` activates at 4K to relieve GPU bottlenecks, water reflections still allocate and render a full `3840x2160` pass; furthermore, because allocation happens only when `spCamera == 0`, changing display resolution live via `VideoMenu` -> `Renderer::ApplyDisplaySettings` leaves `spReflectionTexture` at the stale resolution until `spCamera` is freed.
- **Standalone In-Game Reproduction (`Oblivion64.exe` on `main` `de4912a`):**
  1. Launch `Oblivion64.exe` near Lake Rumare (`coc WeyeExterior`) at `640x480` (creating `spReflectionTexture`), then switch display resolution upward in `Options -> Video` or set `iSceneScale=50` at `4K`.
  2. Observe water reflections continuing to render at the initial `640x480` size after upscale, or staying unscaled at `4K` despite `iSceneScale=50`.

## Hand-off brief

[`../G-28/handoff_G-28_G-31.md`](../G-28/handoff_G-28_G-31.md): shared brief with G-28.
