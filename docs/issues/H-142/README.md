# ~~H-142: A Teleport Weather Pin Scheduled Inside a `coc` Load Is Dropped on Retail but Replayed Into the World on viblivion~~

| Field | Value |
|---|---|
| **ID** | `H-142` |
| **Domain** | Harness / Weather sync + QA Shim load pause |
| **Category / Title** | A Teleport Weather Pin Scheduled Inside a `coc` Load Is Dropped on Retail but Replayed Into the World on viblivion |
| **Status** | ~~**FIXED (weather sync rule 4)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

**Mechanism (R#5007 / V#5027, `s_gre_g51_coc_probe`):** with nothing after a `coc`, the pin used the old `block_end + 15` fallback, 1122–1207, inside Retail's load (cell change 1104, gameplay 1213). Retail delivered the keys in one poll at 1205–1207 and dropped them (console never opened). The shim maps keys inside a Retail load onto the load mark (rel 362), so backquote/`f`/Enter fired in the load pause and the rest of `w 00038EEE 1` was typed into gameplay at rel 363–387: `W` walked and Space jumped, an 87.6 u drift. **Fix:** `weather_sync` rule 4 (`load_safe_pins`). With nothing after a teleport the pin starts at `block_end + 180`; after `coc`/`coe`/`cow` it never starts before Enter + 140 (longest measured Retail load: 121 frames from Enter over 95 cached `coc` teleports). Rule 4 is recorded only for scripts it changes, and it changes no confirmed scenario (only `s_g54_warehouse_moveto_probe` and the two G-51 probes). No confirmed golden has a pin inside a Retail load span. Tests: 3 new in `test_weather_sync.py` (257 pass). **Validated (single pass, build 63, clean shim):** R#5309 vs V#5312, pin at 1287 after the load, largest position gap 6.6 u (was 87.6), head/visual/state 67.26 / 42.16 / 89.09 (was 61.26 / 30.31 / 88.88). Remaining risk for cross-cell `moveto` is tracked as H-143.
