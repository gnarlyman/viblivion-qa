# ~~H-16 (`P2`): `vib_sdl2_shim.cpp` Closed-Loop `face <FormID>`, `VIBQA_FILETIME_WORLD_FRAME` & `VIBQA_FORCE_HIGH_VA=1`~~

| Field | Value |
|---|---|
| **ID** | `H-16` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | `vib_sdl2_shim.cpp` Closed-Loop `face`, `VIBQA_FILETIME_WORLD_FRAME` & `VIBQA_FORCE_HIGH_VA=1` |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Closed-loop `face <FormID>`, `VIBQA_FILETIME_WORLD_FRAME` wired (`R#482` vs `V#508` chorrol pine IoU `0.898 -> 0.978`, core MAD `26.71 -> 10.07`, `0` discrete fails), and `VIBQA_FORCE_HIGH_VA=1` verified (`V#570..V#573` confirmed `high_va=1 reserved_mb=4095.88 regions=2`)

## Evidence & References

[vib_sdl2_shim.cpp:595-611,1487-1541,1964-1998](../../../tools/vib_shim/vib_sdl2_shim.cpp#L1487-L1541), [viblivion_runner.py:1288-1300](../../../src/vibqa/runners/viblivion_runner.py#L1288-L1300), [V#508 vib_f02699.png](<artifacts_root>/artifacts/vib_run_508/vib_f02699.png)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-16 (`P2`): `vib_sdl2_shim.cpp` Closed-Loop `face <FormID>`, `VIBQA_FILETIME_WORLD_FRAME` & `VIBQA_FORCE_HIGH_VA=1`**~~ — **RESOLVED IN `viblivion-qa`**: Added closed-loop `face <FormID>` steering ([vib_sdl2_shim.cpp:1487-1541](../../../tools/vib_shim/vib_sdl2_shim.cpp#L1487-L1541)), wired `VIBQA_FILETIME_WORLD_FRAME` in [viblivion_runner.py:1288-1289](../../../src/vibqa/runners/viblivion_runner.py#L1288-L1289) (verified live `R#482` vs `V#508` chorrol pine IoU `0.898 -> 0.978`, core MAD `26.71 -> 10.07`, `0` discrete fails; [retail_f02699.png](<artifacts_root>/golden/s_city_chorrol/run_482/retail_f02699.png) vs [vib_f02699.png](<artifacts_root>/artifacts/vib_run_508/vib_f02699.png)), and verified `VIBQA_FORCE_HIGH_VA=1` ([vib_sdl2_shim.cpp:1964-1998](../../../tools/vib_shim/vib_sdl2_shim.cpp#L1964-L1998); `V#570..V#573` confirmed `high_va=1 reserved_mb=4095.88 regions=2`).
