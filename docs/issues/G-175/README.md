# G-175: `Main::DrawWorld` (`srp`) Win32 `NiTreeCtrl` Creation on Unpumped `RenderThread` Deadlocks Game (`RT watchdog`)

| Field | Value |
| --- | --- |
| **ID** | `G-175` (promoted from [`S-49`](../S-49/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Concurrency & Win32 Thread Affinity (`PB-008`) |
| **PR Relation** | `OVERLAPS_OPEN_PR(#115)_STILL_PRESENT` |
| **Status** | **OPEN — Runtime-confirmed 20 s `RT watchdog` deadlock on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/Oblivion/Misc/Main.cpp:3780-3787` |

## Evidence

- **Run:** `vib_run_13844` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 1`, `frames_run=221`, `status=timeout`, `wall_seconds=82.63 s`, `clean_quit=false`)
- **Throughput:** `0.0` FPS continuously from `30.2 s` through `77.4 s`
- **Diagnostic:** `RT watchdog: no progress for 20 s, main waiting on 1, render busy 1; crashing for a report`
- **Crash Dump:** `E:\ViblivionQA\dumps\Oblivion64.exe.13684.dmp` (`155.6 MB`; `symbolize_dmp.py` reported `RuntimeError: Oblivion64.exe module not found in minidump` because timeout cut off dump writing)
- **`Harness.log` Tail:**
  ```
  102.533 con: > coc TestingHall
  104.367 con: GetStageDone >> 0.00
  104.367 con: GetStage >> 74.00
  103.483 con: > ssg
  103.683 con: > srp
  ```
- **Analysis:** With `FpsUnlock::bOptRenderThread` enabled (default), `Main::DrawWorld(0)` executes on `RenderThread` (`g_kRtThread`), which has no Win32 message pump. Invoking `srp` (`g_bPendingFirstFrame`) after `ssg` creates/destroys Win32 `NiTreeCtrl` windows on `RenderThread` and races `g_pkCaptureTarget`, stalling `RenderThread` permanently until the 20-second `RT watchdog` fires while the main thread waits on it. PR `#115` overlaps `Main.cpp` but leaves this defect present.

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` with default settings (`FpsUnlock::bOptRenderThread` enabled).
2. Load any save (or start a new game).
3. Open the console (`` ` ``) and execute:
   ```
   coc TestingHall
   ssg
   ```
4. Close the console briefly, reopen it, and execute:
   ```
   srp
   ```
5. Close the console and wait ~20 seconds.
6. **Actual result:** Rendering freezes permanently (`0.0` FPS) until `RT watchdog: no progress for 20 s, main waiting on 1, render busy 1; crashing for a report` terminates the process.

## Proposed Fix

Snapshot the render-pass tree data on `RenderThread` (or build it under `RenderThreadSync()`) and construct/destroy all `NiTreeCtrl` Win32 windows strictly on the Main thread.
