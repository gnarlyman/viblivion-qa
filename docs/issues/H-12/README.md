# ~~H-12 (`P2`): `s_quest_stages.txt` Unclosed `Quest added` Modal Blocking `qa_end.ess`~~

| Field | Value |
|---|---|
| **ID** | `H-12` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | Scenario Script (`s_quest_stages.txt` Unclosed Modal) |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Updated `s_quest_stages.txt:139-165` to dismiss `"Find the Heir"` modal after frame `3181` -> **`R#606`/`V#724` `saves=1/1`, `99.87%` `save_pct`, `0` discrete fails (`92.07%` Headline `+15.32 pp`, `PARTIAL_MATCH`)**

## Evidence & References

[s_quest_stages.txt:139-165](../../../scenarios/scripts/s_quest_stages.txt#L139-L165), [R#606/V#724 cmp](<artifacts_root>/artifacts/cmp_606_724)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-12 (`P2`): `s_quest_stages.txt` Unclosed `Quest added` Modal Blocking `qa_end.ess`**~~ — **RESOLVED IN `viblivion-qa`**: Updated [s_quest_stages.txt:139-165](../../../scenarios/scripts/s_quest_stages.txt#L139-L165) to click/dismiss the `"Find the Heir"` `MessageMenu` modal after shot `3181`; verified on `main-f3128e1` (`R#606`/`V#724` [cmp_606_724](<artifacts_root>/artifacts/cmp_606_724)): both engines save `qa_end.ess` (`saves=1/1`, `99.87%` `save_pct`, `0` discrete save fails, `92.07%` Headline `+15.32 pp` vs `b13`, `PARTIAL_MATCH`).
