# Script::PurgeCellBuffers / TES::ClearAllCells crashes RenderThread in RenderAlphaTestPassList

**Class:** Game Issue (`viblivion`) / Rendering / Threading (`RenderThread`). Discovered incidentally while developing the G-215 `@repro` on Build `#407` (`qa-live-rc8`, `e5b97360`).

**Seen once:** `vib_run_15518`, Build `#407` (`--shim`, `s_repro_idle_long`, `player.PositionWorld -63488 59392 8500 0 Tamriel` then 1-cell `player.SetPos` + `pcb` loop), `exit_code=3221225477` (`0xC0000005` reading `0x10`) at `Oblivion64.exe+0x6d83e8` (`BSBatchRenderer::RenderAlphaTestPassList+0x68`, `ParallaxShader.cpp:3139`).

**Dump:** `F:\ViblivionQA\dumps\kept\vib_run_15518\Oblivion64.exe.31792.dmp`

## Stack Summary
- **Crashing thread `tid=2592` (`RenderThread`):** `0xC0000005` reading `0x10` (`Rcx=0`, `pItem->pGeometry`) at `BSBatchRenderer::RenderAlphaTestPassList+0x68` (`ParallaxShader.cpp:3139`) inside `NiDrawScene -> Main::DrawWorld -> Main::Swap`.
- **Main thread `tid=25576`:** `Script::PurgeCellBuffers` (`TESScriptFunctions.cpp:1024`) -> `TES::ClearAllCells(1, 0)` (completed without `RenderThreadTouch`) -> `TES::CleanUpUnusedTextures(false)` -> `RenderThreadTouch(RT_TOUCH_GENERAL)` (called too late).
- **IOManager thread `tid=16512`:** Concurrently executing `QueuedTreeModel::Run -> BSTreeManager::CreateTreeForReference -> BSTreeModel::CreateArt -> NiDX9Renderer::PrecacheGeometry`.

## Likely Root Cause
`Script::PurgeCellBuffers` (`pcb`) calls `TES::ClearAllCells(1, 0)` before `TES::CleanUpUnusedTextures(false)`. Only `CleanUpUnusedTextures` calls `RenderThreadTouch(RT_TOUCH_GENERAL)` (`TES.cpp:3080`), so `ClearAllCells` unloads exterior cells and frees geometry/pass entries while `RenderThread` is still drawing them.

## Suggested Fix
Call `RenderThreadTouch(RT_TOUCH_GENERAL)` before `tes->ClearAllCells(1, 0)` inside `Script::PurgeCellBuffers` (and audit other `FreeExteriorBuffer` / `ClearAllCells` callers for active `RenderThread` overlap).

## Reproduction
1. In `Oblivion64.exe` with `RenderThread` enabled (default), load `weye` and run `player.PositionWorld -63488 59392 8500 0 Tamriel`, `tgm`, `tai`, `tcl`.
2. Repeat 1-cell `player.SetPos` hops (`4096` units around `(-63488, 59392)`) with `@wait 1f`..`@wait 3f` followed by `pcb` (`vib_run_15518` crashed after 13 hops at frame `204`).
