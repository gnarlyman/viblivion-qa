# ~~H-67: QA Comparator — Unpaused-Key Drift Grows by One per Load, Past the Edge Rule (`s_broadphase_transition_crash`, `s_wave2_services_progression_ui`)~~

| Field | Value |
|---|---|
| **ID** | `H-67` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Comparator — Unpaused-Key Drift Grows by One per Load, Past the Edge Rule (`s_broadphase_transition_crash`, `s_wave2_services_progression_ui`) |
| **Status** | ~~**FIXED in `f71dabc`**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w14: in `V#2684` viblivion changes cell at unpaused keys 102 / 613 / 920 / 1236, Retail at 103 / 615 / 923 / 1240; the last gap (4) is past `CELL_EDGE_KEYS = 3`, giving 2 cell mismatches, a 12,649 u position spike and state 25%. Worker w11: same in services (`V#2871`: R 404/820/1027 vs 400/814/1020 → 8 cell mismatches, 7235 u). **Fix:** `_anchor_cell_segments` in `state_diff.py`: when both tracks change cell the same number of times into the same cells (shift ≤ `max_frame_gap`), each candidate segment between cell changes is re-keyed onto Retail's change key; otherwise keys are kept, so a real route divergence still counts. New metric `cell_anchor_offsets`. Recomputed offline: broadphase `V#2684` state 25 → 93.8 (= `V#2907`); services `V#2871` 8 cell / 7236 u → 0 / 32.1 u (the real Denyiir offset, H-63), `V#2829` yaw 58.4° → 0.10°; `V#2804` unchanged (its 58.4° is real); guard_arrest_jail `V#2716` 25 → 50 (remaining 13.5 u is its early dialogue). Tests in `tests/test_state_edge_and_pitch.py`. Stored comparisons change only when re-compared.
