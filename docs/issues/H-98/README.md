# ~~H-98: QA Comparator — viblivion Slips About 1 Frame per Load Against Retail; Slips Add Up Toward `max_shift` 15~~

| Field | Value |
|---|---|
| **ID** | `H-98` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Comparator — viblivion Slips About 1 Frame per Load Against Retail; Slips Add Up Toward `max_shift` 15 |
| **Status** | ~~**FIXED (QA Shim)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

In `s_wave4_prison_crime_stats_menus` `V#3375`, segment offsets grow 3 → 8 over the loads, so a little extra timing variance (`V#3349`, guard walk −9 frames) pushes the jail segment to −15 / −16, and the state track fails. Proposed (not loosening): anchor each segment on its own load mark, so the error no longer accumulates. Needs a check of where the 1-frame-per-load slip comes from (load-pause end vs the Retail mark). **Root cause (2026-12-08, worker a826):** the comparator only showed the drift; `_anchor_cell_segments` already anchors each segment on its own start. Load marks come from Retail `state.log` rows, which show the previous frame's input (H-74), so the shim sees every load one frame before its mark (`rel − mark = −1` on every snapped non-jail load in 11 runs). The snap in `UpdateLoadPause` then moved the held clock one frame ahead, while `build_shim_frame_lookup` (`state_diff.py:341-392`) maps the first two gameplay frames after a load to the mark. Each load therefore took one gameplay frame off the stretch that followed. Measured offsets per load: prison `V#3375` 3 → 8; `V#3349` 3, 4, 5, 6, 15, 16 (positive); `s_cell_tour` `V#3086` 1 → 4; crime_bounty `V#3240` 1, 2, 8 → 12. **Fix:** the shim also holds the clock on the first gameplay frame (`end_hold=1` in `load_pause: end`); the comparator and `max_shift` 15 are unchanged. Test: `tests/test_load_pause_clock.py`. **Validated (build 53):** prison offsets 3, 3, 3, 3, 4, 4 (`V#3393` 96.43, `V#3394` 96.82, state 99.8); cell_tour 1, 1, 1, 1 (`V#3399` 80.55, was 81.30); crime_bounty no per-load climb (`V#3405` 87.25); guard_arrest_jail `V#3406` 92.03 (was 91.89); dialogue_barter `V#3398` / `V#3407` 98.45 / 98.44 (was 98.78: different random dialogue lines after its one load; the persuasion value and bribe now match Retail). No-load `s_self_cast_timing` `V#3397` is byte-identical to `V#3377` (42/42). Visual dipped slightly in three scenarios (one-frame animation and random-roll shifts, inspected; single pass). The remaining +1 steps come from H-102.
