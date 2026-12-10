# ~~H-51: WebUI — Compare Sidebar Showed "Diff" Instead of a Score~~

| Field | Value |
|---|---|
| **ID** | `H-51` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | WebUI — Compare Sidebar Showed "Diff" Instead of a Score |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Reported as "why do some say Diff". When a scenario's newest viblivion run has not been compared to Retail yet, its latest entry is an `UNDIFFED` placeholder with no score, and the sidebar ([compare.js](../../../src/vibqa/web/static/views/compare.js)) printed the fallback word `Diff`. Seen on `s_wave2_magic_vampire_shrine`, `s_guard_arrest_jail` (runs from `run-viblivion` / `compare-builds --rerun`, which do not compare to Retail) and `s_unlocked_fps_240hz_simulation_parity` (`V#2739`). Now the sidebar shows the last real score in grey with `pending`; the tooltip names the run waiting and the run pair the score comes from.

## Evidence & References

Chromium check on a test server: rows read `61.7% · pending`, `47.4% · pending`, `91.6% · pending`, no console errors
