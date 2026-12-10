# ~~H-101: Retail d3d9 Stand-In Reads at Most 1024 Characters / 256 Shots of `OBLIVION_SHOT_FRAMES`~~

| Field | Value |
|---|---|
| **ID** | `H-101` |
| **Domain** | Harness / Retail Oracle |
| **Category / Title** | Retail d3d9 Stand-In Reads at Most 1024 Characters / 256 Shots of `OBLIVION_SHOT_FRAMES` |
| **Status** | ~~**GUARDED (QA Runner)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`tools/retail_standins/d3d9.cpp:1311` reads the list into `char[1024]` and stops at 256 shots. A longer list fails the read and no shot is taken: `R#3381` (214 shots) captured 0 and was marked failed. `run_retail_capture` now raises a clear error before launch when the list exceeds 1023 characters or 256 shots. The stand-in was not rebuilt, because that would change `standins_sha256` and invalidate every Retail golden.
