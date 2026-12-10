# ~~H-08 (`P1`): `s_lockpick_sneak` Non-Idempotent `Auto Attempt` (ex-`I-02`)~~

| Field | Value |
|---|---|
| **ID** | `H-08` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | `s_lockpick_sneak` Non-Idempotent `Auto Attempt` (ex-`I-02`) |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Added `SetGameSetting fLockPickAutoBase 105` -> **`R#355`/`V#356` `90.3%` head, `100.0%` state (`0` fails, `1` save)**

## Evidence & References

[retail_f02035.png](<artifacts_root>/golden/s_lockpick_sneak/run_355/retail_f02035.png), [vib_f02035.png](<artifacts_root>/artifacts/vib_run_356/vib_f02035.png)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-08 (`P1`): `s_lockpick_sneak` Non-Idempotent `Auto Attempt` (ex-`I-02`)**~~ — **RESOLVED IN `viblivion-qa`**: Added `SetGameSetting fLockPickAutoBase 105` -> `R#355`/`V#356` (`56s`, `90.3%` head, **`100.0%` state (`0` fails, `1` save)**, [retail_f02035.png](<artifacts_root>/golden/s_lockpick_sneak/run_355/retail_f02035.png) vs [vib_f02035.png](<artifacts_root>/artifacts/vib_run_356/vib_f02035.png)).
