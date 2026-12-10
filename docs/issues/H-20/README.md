# ~~H-20 (`P2`): Pipelined Parallel `vibqa sweep` (`6/6`), `PRAGMA busy_timeout=30000` & `TES4_ALLOW_MULTI=1`~~

| Field | Value |
|---|---|
| **ID** | `H-20` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | Pipelined Parallel `vibqa sweep` (`6/6`), `PRAGMA busy_timeout=30000` & `TES4_ALLOW_MULTI=1` |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Enabled concurrent Retail (`6`) + Viblivion (`6`) pool execution with SQLite `PRAGMA busy_timeout=30000` and `TES4_ALLOW_MULTI=1` -> full `63`-scenario sweep (`126` runs + `62` compares) finished in **`697.00s` (`11m 37s`)** with **`126/126` `host_clean=1`** and **`0` `'running'` DB rows**

## Evidence & References

[cli.py:458-459](../../../src/vibqa/cli.py#L458-L459), [db.py:182](../../../src/vibqa/db.py#L182), [viblivion_runner.py:1248](../../../src/vibqa/runners/viblivion_runner.py#L1248), [sweep_main_f3128e1_v7_ws.json](<artifacts_root>/artifacts/sweep_main_f3128e1_v7_ws.json)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-20 (`P2`): Pipelined Parallel `vibqa sweep` (`6/6`), `PRAGMA busy_timeout=30000` & `TES4_ALLOW_MULTI=1`**~~ — **RESOLVED IN `viblivion-qa`**: Added pipelined `--parallel-retail` + `--parallel-viblivion` worker pools ([cli.py:198-201,458-459](../../../src/vibqa/cli.py#L458-L459)), SQLite `PRAGMA busy_timeout=30000` ([db.py:182](../../../src/vibqa/db.py#L182)), and `TES4_ALLOW_MULTI=1` ([viblivion_runner.py:1248](../../../src/vibqa/runners/viblivion_runner.py#L1248)), cutting full 63-scenario sweep wall time (`126` runs + `62` comparisons) to **`697.00s` (`11m 37s`)** with **`126/126` `host_clean=1`** and **`0` `'running'` DB rows** ([sweep_main_f3128e1_v7_ws.json](<artifacts_root>/artifacts/sweep_main_f3128e1_v7_ws.json)).

---
