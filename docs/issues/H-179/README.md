# H-179: Runs Do Not Record the Game Exe Path or sha256

| Field | Value |
|---|---|
| **ID** | `H-179` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | Runs Do Not Record the Game Exe Path or sha256 |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Run summaries and artifacts have only `build_id`; the exe path and hash are not recorded, so which binary a run used (e.g. V#5847 on build 80) can only be inferred from the build row. Record `exe_path` and `exe_sha256` in the run summary at launch, and show them in the WebUI run detail.
