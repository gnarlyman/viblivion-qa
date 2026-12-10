# ~~H-02 (`P1`): Dynamic NPC Facing / Aiming (`s_dialogue_barter`, `s_wave2`, `s_wave3`)~~

| Field | Value |
|---|---|
| **ID** | `H-02` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | Deterministic NPC Restraint & `MoveTo` Offset |
| **Status** | **RESOLVED IN `viblivion-qa`** *(PR #27 CLOSED)* |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Added `SetRestrained 1` (`0001D20A`, `000281b2`) + deterministic `player.moveto 000281b2 0 -55 0` -> `V#364`/`V#368`/`V#370` **`98.67–99.97%` state (`0` fails)**

## Evidence & References

`s_dialogue_barter`, `s_wave2`, `s_wave3` (`R#363..R#369`, `V#364..V#370`)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-02 (`P1`): Dynamic NPC Facing / Aiming (`s_dialogue_barter`, `s_wave2`, `s_wave3`)**~~ — **RESOLVED IN `viblivion-qa`**: Added `SetRestrained 1` (`0001D20A`, `000281b2`) + deterministic `player.moveto 000281b2 0 -55 0` (eliminating Havok zero-offset capsule ejection variance). Verified on `v6` + `b11`: `s_dialogue_barter` (`R#363`/`V#364`: `98.67%` state, `0` fails), `s_wave2_services_progression_ui` (`R#367`/`V#368`: `98.69%` state, `0` fails, [retail_f05305.png](<artifacts_root>/golden/s_wave2_services_progression_ui/run_367/retail_f05305.png) vs [vib_f05305.png](<artifacts_root>/artifacts/vib_run_368/vib_f05305.png)), `s_wave3_persuasion_alchemy_crafting` (`R#369`/`V#370`: `91.25%` headline, `99.97%` state, `0` fails).
