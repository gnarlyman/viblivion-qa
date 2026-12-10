# ~~H-38: QA Runner & Scripts — Sweep Ran Retail Captures Alongside viblivion~~

| Field | Value |
|---|---|
| **ID** | `H-38` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | QA Runner & Scripts — Sweep Ran Retail Captures Alongside viblivion |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Missing goldens were captured while the viblivion pool ran, and any concurrent viblivion window starved Retail (`H-39`): `s_menus_tour` captured at `11.7` fps during a sweep (`R#1780`) vs `49.9` alone (`R#1836`), with pixel-identical shots. A missing golden became the sweep's long pole. Sweeps now capture missing goldens first and start viblivion afterwards (`--overlap-retail` restores the old behaviour). Live check (`h38_verify`, 3 refreshed goldens): `0` of `221` one-second samples had Retail and viblivion running together.

## Evidence & References

`cli.py`; `test_sweep_captures_missing_retail_before_any_viblivion` (fails with overlap forced on)
