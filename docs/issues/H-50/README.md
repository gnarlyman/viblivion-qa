# H-50: QA Comparator — Cell Change at a Load Counted as 6 Cell Mismatches (`s_guard_arrest_jail`)

| Field | Value |
|---|---|
| **ID** | `H-50` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Comparator — Cell Change at a Load Counted as 6 Cell Mismatches (`s_guard_arrest_jail`) |
| **Status** | **OPEN — low** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Build `37` scores lower than build `16` on `s_guard_arrest_jail` in both pairs of runs: `61.7` (`V#2698`) and `54.2` (`V#2716`) vs `67.9` (`V#2215`) and `60.9` (`V#2717`). (An earlier version of this entry said the rerun gave the same scores; those were the old runs' scores, see `H-52`.) The only state difference: build `37` switches from Weye (`000313B2`) to the jail cell (`0002C17C`) a few aligned frames off Retail, so samples `267..272` fall in different cells (max drift `2,885` units); both builds end at the same position and cell. `cell_edge_pairs_skipped` was `0`, so the comparator does not treat this transition as an edge. Next: check why the cell-edge skip did not apply.

## Evidence & References

compare-builds `16` vs `37`
