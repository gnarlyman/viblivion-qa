# ~~H-04 (`P2`): Retail Oracle `RENDER_WINDOW=1` Sun Occlusion Starvation~~

| Field | Value |
|---|---|
| **ID** | `H-04` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | Retail Oracle GPU `HAL` + `RW_OCC=18` |
| **Status** | **RESOLVED IN `d3d9.cpp` & `v6` (`51/51`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Fixed `HAL` desktop init in `d3d9.cpp`, set `DEVTYPE=hal` + `DRAWHASH=0` + `OCCLUSION_WINDOW=18` -> `s_city_chorrol` `73.7s` (`MAD=1.496` vs `vib_263`, `0.000` HAL variance); **`51/51` `v6` Goldens done**

## Evidence & References

`R#336`/`R#337`/`R#343`, `R#338`, `R#339`, [v6_retail_refresh.log](<artifacts_root>/logs/v6_retail_refresh.log)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-04 (`P2`): Retail Oracle `RENDER_WINDOW=1` Sun Occlusion Starvation**~~ — **RESOLVED IN [d3d9.cpp](<local_artifact>) & `v6` (`51/51`)**: Moved `Direct3DCreate9` onto `render_thread` (`Default` desktop) and enabled GPU `OBLIVION_D3D_DEVTYPE=hal` + `OBLIVION_D3D_DRAWHASH=0` alongside `OBLIVION_D3D_RENDER_OCCLUSION_WINDOW=18` in [retail_oracle.py](../../../src/vibqa/runners/retail_oracle.py) and `v6` in [sandbox.py](../../../src/vibqa/sandbox.py). `s_city_chorrol` dropped from `967.9s` REF timeout (`R#333`) to **`73.67s–73.75s`** (`R#336`/`R#337`/`R#343`, `0.000000` MAD HAL determinism) while restoring `spSunGlare` at `f02697` ([run_343 retail_f02697.png](<artifacts_root>/golden/s_city_chorrol/run_343/retail_f02697.png) vs [vib_run_263 vib_f02697.png](<artifacts_root>/artifacts/vib_run_263/vib_f02697.png) `MAD = 1.496` vs `v4` `run_58` `8.972`); all **`51/51` `v6` Retail Goldens** completed with `0` failures in `42m6s` ([v6_retail_refresh.log](<artifacts_root>/logs/v6_retail_refresh.log)).
