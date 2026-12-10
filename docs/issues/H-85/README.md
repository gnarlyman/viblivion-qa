# ~~H-85: QA Runner & Scripts — `s_oblivion_plane` Combat Was Racy; Pinned With `tdetect`~~

| Field | Value |
|---|---|
| **ID** | `H-85` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — `s_oblivion_plane` Combat Was Racy; Pinned With `tdetect` |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker abb9: the console now opens at 980 (after the world-entry pin is ready at 968), runs `tdetect` and closes at 1040; the old console-open at 1076 is removed. No later frame, shot or `exit_frame` moves. **Scores (new shim):** before `R#2143` vs `V#3248` 76.28 / 61.43 / 87.33 (old shim `V#3097` 76.53); after, golden `R#3252`: `V#3257` and `V#3261` both **91.28 / 84.17 / 97.70**, max position drift 0.96 u. **Remaining:** f2775 (52.8%) has a lightning flash on viblivion only (the plane's storm weather, presumably RNG-timed like H-78 / G-43, unproven). Also one save hard-gate check: `sky_weather.default_weather` is 0x67198 in `R#3252` but 0x32E15 in older goldens and on viblivion, while current and override weather match. Suspected shifted random climate pick (G-43 family); the comparator was not loosened.
