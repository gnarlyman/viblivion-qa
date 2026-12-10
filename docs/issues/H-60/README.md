# ~~H-60: QA Comparator — Yaw/Pos Scored the Full Step of a Scripted Turn When the Tracks' Keys Were 1–3 Apart~~

| Field | Value |
|---|---|
| **ID** | `H-60` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | QA Comparator — Yaw/Pos Scored the Full Step of a Scripted Turn When the Tracks' Keys Were 1–3 Apart |
| **Status** | **FIXED IN `viblivion-qa` (`harness/next-fixes-3`, `999888a`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w10: `max_yaw_drift` / `max_pos_drift` are maxima over all samples, and a scripted 45.84° mouse turn whose keys are 1–2 apart (H-31 jitter; e.g. `s_items_use` k=205: Retail 311.78° vs viblivion 357.62°, equal from k=206) scored the sub-check 0. Offsets seen were mixed in sign (-1, +1, +2), i.e. jitter, not a steady delay. Fix: the cell edge rule (`CELL_EDGE_KEYS = 3`) now also applies to yaw, pitch and position — the closest sample within 3 keys on each side, keeping the larger, so a lasting divergence still counts in full; adjusted pairs are counted in `motion_edge_pairs_adjusted` so a real 1–3 frame delay stays visible. Worker's projection with the edge rule alone: `s_items_use` and `s_render_material_decal_zoo_locked` state_memory `83.9 -> 99.9`, `s_crafting_spellmaking_enchant_sigil` `74.6 -> 98.6`. Real numbers: build-53 sweep (running).
