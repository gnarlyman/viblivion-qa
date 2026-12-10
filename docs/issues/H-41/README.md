# ~~H-41: QA Runner & Scripts — `capture-retail` Fixed 240 s Timeout~~

| Field | Value |
|---|---|
| **ID** | `H-41` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | QA Runner & Scripts — `capture-retail` Fixed 240 s Timeout |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`vibqa capture-retail` and `run-ab --retail-timeout` used a fixed `240s`, so every capture of `s_script_actor_queries` (16,762 frames), `s_wave2_crime_combat_havok` (12,149) and `s_world_weather_cmds` (10,836) timed out at ~9,500–11,100 frames (`R#2251`, `R#2253`, `R#2254` and six more). The sweep and worker already sized it from the scenario. Both CLI defaults now use the sweep's formula (`min(2400, max(360, exit_frame*0.20+180))`); an explicit value still overrides it.

## Evidence & References

`cli.py`; `test_capture_retail_timeout_is_sized_to_the_scenario`
