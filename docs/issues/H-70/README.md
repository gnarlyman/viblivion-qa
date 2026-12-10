# ~~H-70: QA Comparator — Load After a Console-Typed `coc` Counted as Play Time (`s_world_weather_cmds`, also `s_guard_arrest_jail`, prison)~~

| Field | Value |
|---|---|
| **ID** | `H-70` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Comparator — Load After a Console-Typed `coc` Counted as Play Time (`s_world_weather_cmds`, also `s_guard_arrest_jail`, prison) |
| **Status** | ~~**FIXED in `22d4b9e`**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w12: when the cell changes on the single gameplay frame that ends a console run, `build_shim_frame_lookup` (`state_diff.py`) reset `last_mode1_cell_change` and never recorded the following load, so no `load_mark` was emitted (`V#2872` `shim.log`: `load_pause: skip f=9191 rel=8998 (no Retail load_mark within 15)`; same skip in `V#2922`, `V#2885`). viblivion then idled 278 frames after the load against Retail's 188 and the unpaused alignment drifted (pos drift 117–279 though final positions match to 0.1 u). Fix: carry the change to the next run. `R#2273`: `shim_at(10070..10184)` now `8998` (was `8998..9112`). New Retail-side input for viblivion only (load marks), no golden recapture needed. Test in `tests/test_state_edge_and_pitch.py`. **Validated:** `V#2958` (`s_world_weather_cmds`, build 53) has no `load_pause: skip` line. A different skip remains in `s_guard_arrest_jail` (`V#2922`, `V#2963`: `skip f=1304/1373 ... cell=0x0002C17C mode=2`), a cell change during a dialogue menu — not yet analysed.
