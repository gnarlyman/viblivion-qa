# ~~H-42: QA Runner & Scripts / WebUI — No Live or Recorded Real Frame Rate~~

| Field | Value |
|---|---|
| **ID** | `H-42` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | QA Runner & Scripts / WebUI — No Live or Recorded Real Frame Rate |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Running jobs showed no frame rate. Shim viblivion runs showed no live frame count at all (`FPSFrames.csv` is written only at exit). The stored `perf.avg_fps` is the virtual 60 Hz value (every sweep result reads `60.0`), so it cannot show regressions. Now: both runners publish a rolling 5 s real fps (viblivion reads the last line of the shim's per-frame `shim_state.jsonl`) on the Board, Queue, Runs and Compare pages, and store `summary.throughput` (`real_fps`, `fps_p10`, `fps_median`, 5 s timeline) with each run. New **Performance** page / `GET /api/perf`: real fps (frames / wall) of every finished run, backfilled for old runs, with concurrency computed from overlapping run spans. Slowdown candidates are flagged only within the same scenario, engine, harness mode and load bucket, and never from one run (viblivion: build median vs previous build, two or more runs each; Retail: last two runs vs the median of the five before). Live-checked: R#2269 `53.2 fps` via `/api/active`; Queue, Runs and Performance pages checked in Chromium with no console errors.

## Evidence & References

`perf.py`, runners, `db.py`, `app.py`, `views/perf.js`; `tests/test_perf.py`; `tools/ui_check.py` (Playwright + Chromium, AGENTS.md §2)
