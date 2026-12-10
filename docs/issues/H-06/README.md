# ~~H-06 (`P3`): Golden Oracle `settle_frames` & `s_wave3` Save Hygiene~~

| Field | Value |
|---|---|
| **ID** | `H-06` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | Oracle `settle_frames` & `s_wave3` Save Hygiene |
| **Status** | **RESOLVED IN `viblivion-qa` (`v6` `51/51`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`settle_frames=24`, 6-icon menu + `Tab`, Tutorial `-162` -> **`R#354` `s_exotic` `saves=1`**, **`R#369`/`V#370` `s_wave3` `saves=1` (`91.25%`)**, **`51/51` `v6` saves OK**

## Evidence & References

`R#354`, `R#363`, `R#369`, `V#370`

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-06 (`P3`): Golden Oracle `settle_frames` & `s_wave3` Save Hygiene**~~ — **RESOLVED IN `viblivion-qa` (`51/51` `v6`)**: Raised `settle_frames` `16->24`, fixed `s_wave3` 6-icon menu + `Tab` (`0x0F`), updated Tutorial `Continue` (`-162`) -> `s_exotic_creatures_weapons` (`R#354`: `11/11` shots, `saves=1`, [qa_end.ess](<artifacts_root>/golden/s_exotic_creatures_weapons/run_354/saves/qa_end.ess)), `s_dialogue_barter` (`R#363`/`V#364`: `saves=1`, [retail_f02648.png](<artifacts_root>/golden/s_dialogue_barter/run_363/retail_f02648.png)), `s_wave3` (`R#369`/`V#370`: `saves=1`, [retail_f06705.png](<artifacts_root>/golden/s_wave3_persuasion_alchemy_crafting/run_369/retail_f06705.png)), and `51/51` `v6` Goldens with `saves >= 1`.
