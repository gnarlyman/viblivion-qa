# ~~H-183: `VIBQA_RETAIL_CLOCK` Auto-Off >60 Hz / VRR, `iMaxFPS=1001` & Proportional Timeout~~

- **Status:** ~~**RESOLVED IN `viblivion-qa` (`17ae834`)**~~
- **Domain:** Harness / QA Runner & Scripts
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `H-183` |
| **Domain / Category** | Harness / QA Runner & Scripts (`viblivion-qa` only) |
| **Status** | ~~**RESOLVED IN `viblivion-qa` (`qa/high-fps-physics-suite` @ `17ae834`)**~~ |
| **Source Location** | `src/vibqa/runners/viblivion_runner.py` (`VIBQA_RETAIL_CLOCK` auto-off >60 Hz / VRR, `Display:iMaxFPS=1001`, proportional `timeout_s`) |
| **Verification** | `tests/test_runners.py` + 408 multi-FPS & VRR matrix runs (`0` hangs/timeouts via `tools/run_physics_fps_matrix.py`) |

## Summary

`viblivion_runner.py` previously injected 60 Hz `VIBQA_RETAIL_CLOCK` timing even when running `--fps > 60` or `--shim-jitter`, and capped `Display:iMaxFPS=0` / 60 Hz timeouts. Fixed strictly inside `viblivion-qa` (`17ae834`):
- Auto-disable `VIBQA_RETAIL_CLOCK` whenever `shim_fps != 60` or `shim_jitter` is active.
- Raise `Display:iMaxFPS=1001` above 60 Hz and scale `timeout_s` proportionally to frame count & rate.
- Verified in `tests/test_runners.py` and across 408 multi-FPS + VRR matrix runs (`0` hangs/timeouts).
