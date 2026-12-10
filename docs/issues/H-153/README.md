# ~~H-153: A Main-Menu-Only Scenario Scores State 50% Plus a Hard Gate From Boot-Frame Player Defaults~~

| Field | Value |
|---|---|
| **ID** | `H-153` |
| **Domain** | Harness / QA Comparator |
| **Category / Title** | A Main-Menu-Only Scenario Scores State 50% Plus a Hard Gate From Boot-Frame Player Defaults |
| **Status** | ~~**FIXED (comparator)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`s_startup_main_menu` (R#5577 / V#5644, V#5715) and `s_main_menu_movie_reset_flash` (R#5578 / V#5646, V#5716) never enter the world (`world_entered_frame` NULL), so the state track aligned raw boot frames 1–13: Retail has the default position (2048, 2048, 128) from frame 1 with modes 3→5→2, viblivion (0, 0, 0) until frame 10 with modes 2→1→1→3→5. Result: 7 mode mismatches, 2899 u drift, state 50% and the discrete-state hard gate (`STATE/SYSTEM FAILURE`). Fix: `orchestrator.py` skips the state track (`comparable: false`, `neither_run_reached_world`) when the scenario is `main_menu_only` in `index.json` and neither run entered the world; report cache v8 → v9. Test `test_main_menu_only_scenario_has_no_state_track`; 261 pass. Re-scored without saving: 5577/5644 82.13 → 99.44 NEAR_MATCH (the remaining diff is the version label, "1.2.0416" vs "Version"), 5578/5646 32.5 → 23.08 (visual still 0, H-156), hard gate cleared.
