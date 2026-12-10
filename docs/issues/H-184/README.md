# ~~H-184: Cross-FPS & VRR Trajectory Alignment (`active_t_sec` / `compare_multi_fps_trajectories`)~~

- **Status:** ~~**RESOLVED IN `viblivion-qa` (`17ae834`)**~~
- **Domain:** Harness / QA Comparator
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `H-184` |
| **Domain / Category** | Harness / QA Comparator (`viblivion-qa` only) |
| **Status** | ~~**RESOLVED IN `viblivion-qa` (`qa/high-fps-physics-suite` @ `17ae834`)**~~ |
| **Source Location** | `src/vibqa/compare/state_diff.py:1599` (`compare_multi_fps_trajectories`, elided `active_us` / `active_t_sec`, `100 u` teleport threshold, sub-frame candidate windowing) |
| **Verification** | `tests/test_state_diff.py` + 408 multi-FPS & VRR matrix runs (`tools/run_physics_fps_matrix.py`) |

## Summary

`state_diff.py` previously lacked time-normalized trajectory comparison across mismatched framerates (`60/90/120/144/240 Hz` and variable-dt VRR). Fixed strictly inside `viblivion-qa` (`17ae834`):
- Added `compare_multi_fps_trajectories` aligning trajectories by elided gameplay active time (`active_us` / `active_t_sec`), excluding paused/load spans (`H-23`), handling discrete `>= 100 u` teleports uniformly, and performing raw sub-frame candidate windowing.
- Covered by `tests/test_state_diff.py` and `tools/run_physics_fps_matrix.py`.
