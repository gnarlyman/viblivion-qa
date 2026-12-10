# ~~H-07 (`P1`): `MQ01` Tutorial Modals Blocking `qa_end` (ex-`I-01`)~~

| Field | Value |
|---|---|
| **ID** | `H-07` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | `MQ01` Tutorial Modals Blocking `qa_end` (ex-`I-01`) |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Real paused `--shim` console typing fixes `s_script_actor_queries` (`V#342` `saves=1`); `endurance`+`ResetHealth` fixes `s_death_load` (`V#414` `0` fails) & `s_coast_fort` (`V#413` `saves=1`, `0` quest diffs)

## Evidence & References

`V#342`, `V#413`, `V#414`

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-07 (`P1`): `MQ01` Tutorial Modals Blocking `qa_end` (ex-`I-01`)**~~ — **RESOLVED IN `viblivion-qa`**: Real paused `--shim` console typing resolves `s_script_actor_queries` (`V#342`: `saves=1`, `0` overencumbered modal); `player.setav endurance` + `ResetHealth` resolves `s_death_load` (`R#387`/`V#414`: `saves=1`, **`98.70%` state, `0` fails**) and `s_coast_fort` (`R#384`/`V#413`: `saves=1`, `0` quest diffs, [vib_f02687.png](<artifacts_root>/artifacts/vib_run_413/vib_f02687.png)).
