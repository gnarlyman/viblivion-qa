# ~~H-13 (`P2`): Retail HAL `RENDER_WINDOW=1` HDR / Cubemap / Water Starvation (`retail_oracle.py`)~~

| Field | Value |
|---|---|
| **ID** | `H-13` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | Retail Oracle HAL `RENDER_WINDOW=1` HDR/Cubemap/Water Starvation |
| **Status** | **RESOLVED IN `viblivion-qa` (`v7`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`retail_oracle.py` + `sandbox.py` `v7` switched to `OBLIVION_D3D_RENDER_WINDOW=0` + `HAVOK:fMaxTime=0.0166667`, and all **`63/63` confirmed Retail Goldens** refreshed during `main-f3128e1` sweep (`126/126` `host_clean=1`)

## Evidence & References

[retail_oracle.py:394](../../../src/vibqa/runners/retail_oracle.py#L394), [sandbox.py:290-303](../../../src/vibqa/sandbox.py#L290-L303), [sweep_main_f3128e1_v7_ws_report.md](../../../docs/reports/sweep_main_f3128e1_v7_ws_report.md)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-13 (`P2`): Retail HAL `RENDER_WINDOW=1` HDR / Cubemap / Water Starvation (`retail_oracle.py`)**~~ — **RESOLVED IN `viblivion-qa` (`v7`)**: Switched `retail_oracle.py` ([retail_oracle.py:394](../../../src/vibqa/runners/retail_oracle.py#L394)) and `sandbox.py` `oracle_fingerprint` `v7` ([sandbox.py:290-303](../../../src/vibqa/sandbox.py#L290-L303)) to `OBLIVION_D3D_RENDER_WINDOW=0` + `HAVOK:fMaxTime=0.0166667`, and refreshed all **`63/63` confirmed Retail Goldens** during the `main-f3128e1` sweep ([sweep_main_f3128e1_v7_ws_report.md](../../../docs/reports/sweep_main_f3128e1_v7_ws_report.md)).
