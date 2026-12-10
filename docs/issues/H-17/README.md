# ~~H-17 (`P2`): Deterministic Weather (`fw 00038EEE 1` after `coc`) & `GameHour = 12.0` Pinning~~

| Field | Value |
|---|---|
| **ID** | `H-17` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | Deterministic Weather (`fw 00038EEE 1`) & Noon (`GameHour = 12.0`) Pinning |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`weather_sync.py` deterministic weather/noon pinning + `s_weather_dawn_cloudy_overcast_audio` opt-out verified live (`R#520` vs `V#521` `98.48%` headline, `202` sounds / `5` voices / `2` music)

## Evidence & References

[weather_sync.py:14-92](../../../src/vibqa/weather_sync.py#L14-L92), [V#521 vib_f03750.png](<artifacts_root>/artifacts/vib_run_521/vib_f03750.png)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-17 (`P2`): Deterministic Weather (`fw 00038EEE 1` after `coc`) & `GameHour = 12.0` Pinning**~~ — **RESOLVED IN `viblivion-qa`**: [weather_sync.py:14-92](../../../src/vibqa/weather_sync.py#L14-L92) pins Clear/Oblivion weather and noon `GameHour = 12.0` with `s_weather_dawn_cloudy_overcast_audio` opted out in `WEATHER_PIN_OPTOUT_SCENARIOS`; verified live `R#520` vs `V#521` (`98.48%` headline, `202` sounds / `5` voices / `2` music, [V#521 vib_f03750.png](<artifacts_root>/artifacts/vib_run_521/vib_f03750.png)).
