# ~~H-144: A viblivion Run Silently Loses Its Retail Reference When the Golden Is Outside the Artifacts Root~~

| Field | Value |
|---|---|
| **ID** | `H-144` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | A viblivion Run Silently Loses Its Retail Reference When the Golden Is Outside the Artifacts Root |
| **Status** | ~~**FIXED (runner)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`_extract_retail_run_reference` (`viblivion_runner.py:709`) resolves the golden as `cfg.artifacts_root / rel_path`. With a scratch artifacts root, goldens under `E:\ViblivionQA\golden` aren't found and the run continues with no warning. Without the load mark the shim skips the load pause (`shim.log`: `no Retail load_mark within 15`, `marks=0 skipped=1`), so input timing shifts by about 90 frames and the comparison is meaningless. Hit by scratch runs in `scratchpad\g54\root1` (V#5267, V#5268, V#5270; claims corrected in G-51 and G-72) and the first `g54c` batch (V#5489–5504, discarded). Normal runs under the real root are unaffected. Fix: warn or fail when `retail_run_id` is given but its state log can't be found; resolve absolute paths and the real golden root. Related: copying the live DB for a scratch root carries over other sessions' `status='running'` rows (2 in `g54c`, 6 in `root1`; marked `interrupted` in the scratch copies only). **Fix (2026-12-08):** `_load_retail_reference_for_scenario` now raises `FileNotFoundError` when the named `retail_run_id` is ok but none of its state logs is readable under `artifacts_root`, instead of silently falling back to another golden or to none. Checked first: all 671 ok Retail runs in the real DB have their state log on disk, so normal runs are unaffected. Without a named run the old search is unchanged. Tests: `tests/test_retail_reference_missing.py` (2); 259 pass.
