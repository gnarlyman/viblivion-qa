# ~~H-36: QA Comparator — Save Missing Only in the Retail Golden Hard-Fails viblivion~~

| Field | Value |
|---|---|
| **ID** | `H-36` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | QA Comparator — Save Missing Only in the Retail Golden Hard-Fails viblivion |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

A checkpoint missing in both runs was skipped, but one missing only in Retail scored `0%` plus a save hard gate. A viblivion run that reached the scenario's end save was therefore scored below one that failed like the defective golden (`H-21` item 2: weather-sync keys trap Retail in a menu, 0 Retail saves in `s_lockpick_sneak`, `s_wave2_services_progression_ui`, `s_wave3_persuasion_alchemy_crafting`, `s_havok_alchemy_traps`). Now listed as `missing_in_retail` with `scored: false`: no hard gate, excluded from the save track, shown as a warning in the WebUI. A save missing in viblivion still fails. Compare cache `v7`.

## Evidence & References

`orchestrator.py`; `test_web_api.py` cross-engine save assertions
