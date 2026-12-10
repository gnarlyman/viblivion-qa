# ~~H-19 (`P2`): Retail Oracle `build_retail_input_with_saves` Enter Timing & Checkpoint Spacing~~

| Field | Value |
|---|---|
| **ID** | `H-19` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | Retail Oracle `build_retail_input_with_saves` Enter Timing & Checkpoint Spacing |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Sent `0x1C` (Enter) after `max(28, len(save_cmd) + 12)` (`29` frames for `save qa_roundtrip`, hitting frame `953` before `i`/`p` under Retail dinput8 2-frames/char `text`). Fixed to `max(28, (len(save_cmd) * 2) + 6)` + checkpoint spacing guard; re-verified live (`V#493 -> Retail` `1,066,091 B` `93.43%`, `V#557 -> Retail` `980,201 B` `97.46%`)

## Evidence & References

[retail_oracle.py:62-163](../../../src/vibqa/runners/retail_oracle.py#L62-L163), [test_cross_save.py:376-442](../../../tests/test_cross_save.py#L376-L442)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-19 (`P2`): Retail Oracle `build_retail_input_with_saves` Enter Timing & Checkpoint Spacing**~~ — **RESOLVED IN `viblivion-qa`**: `build_retail_input_with_saves` ([retail_oracle.py:62-163](../../../src/vibqa/runners/retail_oracle.py#L62-L163)) previously sent `0x1C` (Enter) after `max(28, len(save_cmd) + 12)` frames (`29` frames for `save qa_roundtrip`, pressing Enter at frame `953` before `i`/`p` under Retail dinput8 2-frames/char `text`). Fixed to `max(28, (len(save_cmd) * 2) + 6)` (`L142`) + checkpoint spacing guard (`L146`), covered by [test_cross_save.py:376-442](../../../tests/test_cross_save.py#L376-L442) (`test_build_retail_input_with_saves_enter_timing_and_checkpoint_spacing`), and re-verified live (`V#493 -> Retail` `1,066,091 B` `93.43%`, `V#557 -> Retail` `980,201 B` `97.46%`).
