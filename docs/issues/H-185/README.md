# ~~H-185: Deterministic VRR Jitter Virtual Clock (`VIBQA_SHIM_JITTER` in `vib_sdl2_shim.cpp`)~~

- **Status:** ~~**RESOLVED IN `viblivion-qa` (`17ae834`)**~~
- **Domain:** Harness / QA Shim
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `H-185` |
| **Domain / Category** | Harness / QA Shim (`viblivion-qa` only) |
| **Status** | ~~**RESOLVED IN `viblivion-qa` (`qa/high-fps-physics-suite` @ `17ae834`)**~~ |
| **Source Location** | `tools/vib_shim/vib_sdl2_shim.cpp:4335` (`VIBQA_SHIM_JITTER`, `dt_us` in `shim_state.jsonl`), `src/vibqa/{cli.py,runners/viblivion_runner.py,compare/orchestrator.py,worker.py}` (`--shim-jitter`) |
| **Verification** | Verified across all 17 matrix scenarios (`b96` & `b102` VRR sweeps; uncovered & confirmed [G-88](../G-88/README.md) `>100 FPS` push drop) |

## Summary

Added a deterministic variable-refresh-rate (`VRR`) virtual clock (`VIBQA_SHIM_JITTER`) in `tools/vib_shim/vib_sdl2_shim.cpp` cycling through `60, 144, 240, 90, 120, 200, 75, 165 Hz`, logging per-frame `dt_us` in `shim_state.jsonl`, and plumbed `--shim-jitter` across CLI, runner, orchestrator, and worker (`17ae834`). Used to uncover and verify the >100 FPS `0.01s` pushing drop ([G-88](../G-88/README.md)) and VRR convergence across all 17 matrix scenarios.
