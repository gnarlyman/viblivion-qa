# ~~H-45: WebUI / QA Comparator — Board Paired New viblivion Runs With Retail Runs That Cannot Be Goldens~~

| Field | Value |
|---|---|
| **ID** | `H-45` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | WebUI / QA Comparator — Board Paired New viblivion Runs With Retail Runs That Cannot Be Goldens |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

The Board's pending ("undiffed") pairs used the newest finished Retail run of a scenario regardless of its inputs ([db.py](../../../src/vibqa/db.py) `list_comparisons`), so a capture with old stand-ins, an edited script, or a non-default frame sleep (`H-44`) could be shown as the baseline of a pending diff; and such captures were counted as "new runs not compared" although they can never be compared. Found when the 63 `H-44` experiment captures appeared on every tile. Now `list_comparisons(golden_ok=...)` only pairs Retail runs that pass `retail_inputs_current` (the check sweeps and the worker use), `/api/runs` returns `golden_current` per Retail run, and the Board labels the others "not a baseline" instead of counting them ("new runs not compared" 44 -> 19). Hashes of scripts and stand-ins are cached by path, size and mtime, so `/api/comparisons?limit=500` takes ~0.65 s (4.4 s without the cache).

## Evidence & References

tests `test_runs_api_flags_retail_captures_that_cannot_be_goldens` (mutation-checked), web fixtures now record `capture_inputs` like real captures
