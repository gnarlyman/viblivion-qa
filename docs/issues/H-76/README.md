# ~~H-76: Retail Oracle — Weather-Pin Opt-Out Not in the Capture Fingerprint~~

| Field | Value |
|---|---|
| **ID** | `H-76` |
| **Domain** | Harness / QA |
| **Category / Title** | Retail Oracle — Weather-Pin Opt-Out Not in the Capture Fingerprint |
| **Status** | ~~**FIXED in `5253ca7`**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Opting `s_spawn_guard_fp` out of the weather/GameHour pin (`29a2403`) removed typed console input from Retail's stream, but the sweep reused golden `R#2163`, captured with the pin (`missing_retail=7` for 9 changed scenarios; `V#3155` visual `None`, state 96.57). `capture_inputs_fingerprint` now records `weather_pin_optout` for opted-out scenarios except the five opted out before their first golden (`_OPTOUT_SINCE_FIRST_GOLDEN`), and the legacy-golden check rejects it; test `test_fingerprint_records_new_weather_pin_optout`. After the fix the sweep captured `R#3167` and state went to 100.0.
