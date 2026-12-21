# AI-309: AI play refused builds with the game's render thread (rhi_worker_present)

- **Domain:** AI Play / QA Shim (turn gate, `tools/vib_shim/vib_sdl2_shim.cpp`)
- **Status:** **Fixed in harness (`de38a23`), verified** on build 323.
- **Seen in:** `20261219_114353_1139` (Haiku) and `20261219_114353_3ca1` (DeepSeek), build 323 (`review115-971ad24775`: main `66e2ce4` + new-coke/viblivion#115, PR head `971ad24`). Both stopped at turn 0 with `gate_error`, detail `vkQueuePresentKHR ran off the main thread (iRHIWorkerThreads != 0)`.

## Cause

- Current Viblivion builds hand the frame's Swap to a render thread (`Main.cpp` `RenderThreadSwap`, kill switch `VIBLIVION_OPT=RenderThread=0`, on by default). Build 135 predates it.
- The turn gate refused any present off the main thread, because the turn screenshot and the sampled state must be the same frame.
- The shim already handles the render thread for sweeps (H-280): the main-thread clock latches "rt mode" and `RtShotSync` waits at HarnessTick until every frame handed to the render thread has presented. The turn gate ran before that wait and never used it.

## Fix

- With rt mode latched, the drain point now runs `RtShotSync` before `TurnGate`. The screenshot is written and the render thread is idle before the gate samples the state and holds.
- Off-main presents are refused only when rt mode is not latched (no main-loop clock, RHI workers, startup movies).
- Real players keep the default (render thread on); a first fix that set `RenderThread=0` was replaced at the user's request.
- `POST /api/ai/sessions` accepts `cross_build` (passes `--cross-build`) to continue a checkpoint saved on another build.

## Verification

- `20261219_115237_932d`: build 323, default settings, mock walk across Anvil. Shim log: `rt mode from f=131`, 91 `TURN capture ... ok=1`, no `ok=0`, no sync timeouts, no gate error. Frame `t0027.png` shows the crosshair on "Wooden Door to Lelles' Quality Merchandise" at the turn `go_to` arrived there.
- Live: DeepSeek `20261219_115927_aea3` and Haiku `20261219_115927_aea9` play on build 323.
- `tests/test_ai_start.py::test_a_cross_build_start_continues_a_checkpoint_from_another_build`.
