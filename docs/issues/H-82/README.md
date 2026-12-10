# H-82: QA Shim / Comparator — A Load More Than 15 Frames Before Its Retail Mark Becomes Extra Gameplay Time

| Field | Value |
|---|---|
| **ID** | `H-82` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Shim / Comparator — A Load More Than 15 Frames Before Its Retail Mark Becomes Extra Gameplay Time |
| **Status** | **TRIGGER FIXED by H-83; general mechanism still open (low)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`V#3207` `shim.log`: `load_pause: skip f=6675 rel=6418 (no Retail load_mark within 15) cell=0x0002C17C`; Retail's jail mark is rel 6483 (G-57 makes viblivion 65 frames early), so the clock is not held and the jail segment is 34 keys longer. `_anchor_cell_segments` offsets are `[1, 2, 0, 1, 2, 3, -34]`; `-34` exceeds `max_shift` 15, so nothing is re-anchored (a `max_shift=40` what-if anchors but raises cell mismatches 34 → 37, since the surplus samples have no Retail counterpart). Proposed (not loosening): either hold the shim's script clock from an early cell-change load to the next unconsumed mark when no script events fall in between (log `snapped_early`), or anchor each segment on its own start and report surplus keys as `segment_length_delta` plus a `dialogue_tail_delta` finding so G-57 stays visible. **Update (2026-12-08):** the 65-frame early load came from H-83, and both jail cases now snap. The comparator/shim handling proposed here only matters if some other cause makes a load land more than 15 frames early.
