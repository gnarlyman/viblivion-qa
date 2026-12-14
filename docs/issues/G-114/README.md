# G-114: VSync Off (`iPresentInterval=0`) Feels More Stuttery / Less Smooth Despite High FPS Compared to VSync On at Native Display Refresh/Resolution

| Field | Value |
|---|---|
| **ID** | `G-114` |
| **Domain** | Game Issue (candidate) / Frame Pacing, Vulkan Present Mode & High-FPS Interpolation (`VkDevice` / `FpsUnlock`) |
| **Category / Title** | VSync Off (`iPresentInterval=0`) Feels More Stuttery / Less Smooth Despite High FPS Compared to VSync On at Native Display Refresh/Resolution |
| **Status** | **OPEN — user-reported; needs `FPSFrames.csv` frame-pacing trace, Vulkan `VkPresentModeKHR` audit & `FpsUnlock` interpolation phase check** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

User-reported 2026-12-12: with VSync turned Off (`iPresentInterval=0`), even when running at very high frame rates (e.g., ~200+ FPS), camera/world motion feels noticeably more stuttery and less smooth than with VSync On locked to the native refresh rate / native resolution of the display.

### Primary Technical Suspects to Audit

1. **Vulkan Swapchain Present Mode & Display Delivery Cadence (`VkDevice.cpp` `CreateSwapchain`):**
   - Check whether `iPresentInterval=0` selects `VK_PRESENT_MODE_MAILBOX_KHR` vs `VK_PRESENT_MODE_IMMEDIATE_KHR` (and how borderless windowed DWM composition interacts with VRR / G-Sync / FreeSync).
   - Under `MAILBOX` (or non-VRR DWM borderless composition) when rendering at a non-multiple of display refresh (e.g., ~234 FPS on a 120/144/165/240 Hz panel), dropped/replaced swapchain images produce uneven `1x` vs `2x` scanout intervals (classic visual judder despite a high average FPS readout).
   - Also check frames-in-flight fence pacing (`MAX_FRAMES_IN_FLIGHT`) and CPU-GPU queue submission burstiness when unthrottled.
2. **High-FPS Physics Substep / Camera Interpolation Beat (`FpsUnlock.cpp`, `PlayerCharacter.cpp`, `bhkWorld`):**
   - At unlocked/variable frame times (e.g., ~234 FPS = `4.27 ms`), fixed-step Havok (`60 Hz` with `bPhysicsInterpolation=1`, or `120 Hz` with `bPhysicsInterpolation=0`) steps on a non-integer frame ratio (`3` vs `4` render frames per physics tick).
   - Audit every player, camera, 1st-person arm, and nearby actor transform path to verify zero un-interpolated state leaks or interpolation-alpha (`alpha = acc / fixedStep`) clamping/overshoot glitches on non-synced `dt` steps.
3. **Frame-Limiter Sleep Quantum (`FpsUnlock.cpp` `iMaxFPS`) & Raw Mouse Polling Beat (`InputSDL.cpp`):**
   - If `iMaxFPS > 0` is used with VSync Off, check `Sleep` timer resolution vs QPC spin-wait jitter in `FPSFrames.csv`; also check discrete integer `SDL_GetRelativeMouseState` pixel counts beating against 500/1000 Hz USB mouse polling at 200–500 FPS.

## Evidence & References

Reported 2026-12-12.
