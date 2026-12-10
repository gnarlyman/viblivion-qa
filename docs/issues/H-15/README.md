# ~~H-15 (`P2`): `ess_diff.py` Equal-Size Payload, Progression & Created-Form Parity~~

| Field | Value |
|---|---|
| **ID** | `H-15` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | `ess_diff.py` Equal-Size Payload, Progression & Created-Form Parity |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Implemented `iLevelUpCount`, `attribute_skill_counts`, `ready_to_level_up`, `ActiveEffectList`, equal-flag `world_record_payload_diffs`, created-form payload SHA/size diffing, and scoped `QUST 0x000135ED` `flags==0x08000000` vars `31..36` exemption in `ess_diff.py` + `orchestrator.py` v5

## Evidence & References

[ess_diff.py:2423-2465,3150-3243](../../../src/vibqa/compare/ess_diff.py#L2423-L2465), [orchestrator.py:38](../../../src/vibqa/compare/orchestrator.py#L38)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-15 (`P2`): `ess_diff.py` Equal-Size Payload, Progression & Created-Form Parity**~~ — **RESOLVED IN `viblivion-qa`**: Implemented `iLevelUpCount`, `attribute_skill_counts`, `ready_to_level_up`, `ActiveEffectList`, equal-flag `world_record_payload_diffs`, created-form payload SHA/size diffing, and scoped `QUST 0x000135ED` `flags==0x08000000` vars `31..36` exemption in [ess_diff.py:72-88,664-739,2423-2465,3150-3243](../../../src/vibqa/compare/ess_diff.py#L2423-L2465) + [orchestrator.py:38](../../../src/vibqa/compare/orchestrator.py#L38) (`v5`).
