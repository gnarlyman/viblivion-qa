# ~~H-33 (`P1`): Retail Golden Reuse Ignores Scenario Script and Stand-In Changes~~

| Field | Value |
|---|---|
| **ID** | `H-33` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | QA Runner & Scripts — Retail Golden Reuse Ignored Script and Stand-In Changes |
| **Status** | **RESOLVED IN `viblivion-qa` (`69d1141`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`compute_retail_oracle_fingerprint` covered settings only, so an edited scenario reused a stale golden (`V#1242` `82.38%` vs pre-edit `R#1008`: invalid). Goldens now record `capture_inputs` (script sha + stand-in DLL shas), and reuse requires a match, with a dated legacy window (`retail_inputs_current`). Verified: the next full sweep reported `missing_retail=1` for the edited underwater scenario and captured `R#1394` with matching inputs.

## Evidence & References

`retail_oracle.py`, `cli.py`, `worker.py`; `test_golden_reuse_requires_current_script_and_standins`

## Detailed Notes (Section D2 — Open Harness / QA / Oracle Items (`H-21`..`H-30`, Strictly in `viblivion-qa`))

- ~~**H-33 (`P1`): Retail Golden Reuse Ignores Scenario Script and Stand-In Changes**~~ — **RESOLVED IN `viblivion-qa` (`69d1141`)**: goldens record `capture_inputs` (script and stand-in DLL hashes), and reuse requires a match (`retail_inputs_current`). On 2026-12-07 the full sweep reported `missing_retail=1` for the edited `s_wave3_underwater_stealth_mounted` and captured `R#1394` with matching inputs. Original report:
  - **What the fingerprint covers:** `compute_retail_oracle_fingerprint` ([sandbox.py](../../../src/vibqa/sandbox.py)) covers the INI, resolution, `ffdup`, the state cadence and `weather_sync`. It does **not** cover the scenario script (`scenarios.script_sha256` is stored per scenario but never compared) or the stand-in DLL binaries.
  - **Evidence (2026-12-07):** after `s_wave3_underwater_stealth_mounted.txt` was edited (sha `9b84e368…` -> `c814d859…`), `vibqa sweep` reported `missing_retail=1` (only the other scenario), reused `R#1008` (captured from the old script) and compared `V#1242` against it. That `82.38%` headline is therefore invalid.
  - **Fix:** add `script_sha256` and the stand-in DLL hashes to the fingerprint, so edited scenarios and stand-in swaps force a recapture. Bump the fingerprint `version`.
