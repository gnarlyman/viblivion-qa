# ~~H-89: QA Runner — Shot Frames Come From the Database, the Script From Disk; Nothing Checks They Match~~

| Field | Value |
|---|---|
| **ID** | `H-89` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner — Shot Frames Come From the Database, the Script From Disk; Nothing Checks They Match |
| **Status** | ~~**FIXED (QA Runner)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker a022: at 11:55:23 UTC another checkout wrote an old `index.json` entry back to the shared database. `V#3260` then ran the new `s_creature_brawl` script with the old shot frames and scored 0 shots (visual None). The `scenarios` row has `script_sha256`, but the runner never compares it with the file. Fix: refuse to run, or re-sync from `scenarios/index.json`, when the row's sha differs from the script file's sha. **Fix (2026-12-08):** `scenarios.get_current_scenario` compares the DB row's `script_sha256` with the script file. If they differ, it re-syncs from this checkout's `index.json` when that entry matches the file (keeping the review status), and otherwise refuses to run. Used by `run_retail_capture`; `run_viblivion_scenario` uses it too once its file is committed with H-87. Tests: `tests/test_scenario_current.py`. `run_viblivion_scenario` now uses `get_current_scenario` too (committed with H-87).
