# S-49: `Main::DrawWorld` (`srp`) Creates/Destroys Win32 `NiTreeCtrl` Windows on Unpumped `RenderThread` and Races `g_pkCaptureTarget`

- **Domain:** Game Issue -> Concurrency / Win32 Thread Affinity & UAF (`PB-008`)
- **Severity:** MEDIUM
- **Location:** `src/Oblivion/Misc/Main.cpp:3780-3787`
- **PR Relation:** Overlaps open PR `#115` (still present)

## Root Cause
With `FpsUnlock::bOptRenderThread` enabled (default), `Main::DrawWorld(0)` runs on `RenderThread` (`g_kRtThread`). Executing `if (g_bPendingFirstFrame)` (`srp` console command) inside `DrawWorld(0)` after `RenderThreadRelease()` creates Win32 `NiTreeCtrl` HWNDs on `RenderThread` (which has no Win32 message pump, permanently hanging the `"Render Passes"` window) and attempts cross-thread `DestroyWindow` on Main-thread `ssg` windows (which fails with `ERROR_ACCESS_DENIED`, leaving `GWLP_USERDATA` pointing to freed `NiTreeCtrl` memory) while racing unsynchronized Main-thread accesses to `g_pkCaptureTarget`.

## Proposed Fix
Snapshot the render-pass tree data on `RenderThread` (or build it under `RenderThreadSync()`) and construct/destroy all `NiTreeCtrl` Win32 windows strictly on the Main thread.

- **Audit Unit / Packet:** `AU-0-3-2` / `PKT-au032-03` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
- **PR Relation:** `OVERLAPS_OPEN_PR(#115)_STILL_PRESENT`
- **Status:** **PROMOTED -> [`G-175`](../G-175/README.md)** (confirmed 20 s `RT watchdog` deadlock after `ssg` -> `srp` in `vib_run_13844`, Build `#355`, `--guard-heap 1`; `OVERLAPS_OPEN_PR(#115)_STILL_PRESENT`)
