# ~~H-52: QA Runner — `compare-builds` Never Compared Its Own Runs to Retail and Silently Showed Older Runs' Scores~~

| Field | Value |
|---|---|
| **ID** | `H-52` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | QA Runner — `compare-builds` Never Compared Its Own Runs to Retail and Silently Showed Older Runs' Scores |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Found when the user asked why runs were "pending" after a full sweep. `compare-builds` only compared build A with build B; its "vs Retail" columns came from `find_retail_comparison_summary`, which, when the run had no stored Retail comparison, fell back to the latest stored score of any run of that build. So `compare-builds 16 37 --rerun` started 4 new runs (`V#2714..V#2717`) but reported the scores of the old sweep runs (`V#2167`, `V#2652`, `V#2215`, `V#2698`), which is why the "rerun" matched them to the decimal; I reported that as a reproduction, which was wrong. The new runs were also left uncompared, so the Board and Compare showed them as pending. Now `compare-builds` compares every run it uses against the scenario's current golden (same fingerprint and inputs rule as sweeps) and stores it (`retail_comparisons_needed`, [cli.py](../../../src/vibqa/cli.py)), and the report marks any score still taken from another run (`retail_a_from_other_run` / `retail_b_from_other_run`). Verified: `compare-builds 16 37 --no-run` on the two scenarios now reports each run's own score (`V#2715` 54.9, `V#2726` 67.6, `V#2717` 60.9, `V#2716` 54.2; none borrowed); my 11 other uncompared runs were compared with the same helper.

## Evidence & References

test `test_compare_builds_compares_its_runs_against_retail_and_flags_borrowed_scores` (mutation-checked)
