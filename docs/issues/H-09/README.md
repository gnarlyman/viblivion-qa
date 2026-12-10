# ~~H-09 (`P2`): Missing Optional Voice Probe Accounting (ex-`I-03`)~~

| Field | Value |
|---|---|
| **ID** | `H-09` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | `AudioManager` Optional Voice `loadfail` Accounting (ex-`I-03`) |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`_detect_expected_voice_loadfails()` in `subsystem_diff.py` keeps strict `0` on real failures while accounting for documented missing-BSA probes

## Evidence & References

[subsystem_diff.py](../../../src/vibqa/compare/subsystem_diff.py) (`V#348`, `V#368`, `V#370`)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-09 (`P2`): Missing Optional Voice Probe Accounting (ex-`I-03`)**~~ — **RESOLVED IN `viblivion-qa`**: `_detect_expected_voice_loadfails()` in [subsystem_diff.py](../../../src/vibqa/compare/subsystem_diff.py) keeps strict `0` on real failures while accounting for documented missing-BSA probes -> `100.0%` Audio on `V#348` (`2/2`), `V#368` (`1/1`), `V#370` (`1/1`).
