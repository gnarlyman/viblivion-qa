# ~~H-55: WebUI Compare — Scenarios Compared Long Ago Looked "vib only"; Opening an Uncompared Retail Pair Jumped to Another Scenario~~

| Field | Value |
|---|---|
| **ID** | `H-55` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | WebUI Compare — Scenarios Compared Long Ago Looked "vib only"; Opening an Uncompared Retail Pair Jumped to Another Scenario |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes-2`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

User report on `s_crime_bounty_jail_stolen_confiscation`: no comparison shown, and picking its last Retail run switched to another scenario. Proven causes: (1) `/api/comparisons` cut the list to the newest `500` across all scenarios, and this scenario's only comparisons (`R#558..566` vs `V#559..568`, builds `13`/`15`) were older, so the page saw only the new runs `V#2742`/`V#2743` and labelled it "vib only"; (2) `R#1771` (its newest Retail run) has the current script but older Retail stand-in DLLs, so it is not a valid golden (`H-33`/`H-40`) and no pending pair was made; (3) opening Retail `#1771` vs viblivion `#2743` had no workspace item for a never-compared Retail pair, so the page fell back to the newest comparison of any scenario; once that was fixed, a live refresh replaced the opened pair with the scenario's latest. Fix: the list keeps every scenario's newest comparison beyond the limit (new test, fails without the fix); a Retail/viblivion pair opened by hand is built from its runs and computed on open; hand-opened pairs are not replaced by live refreshes, and the live banner says so. Data: only `s_crime_bounty_jail_stolen_confiscation` and `s_render_material_decal_zoo_locked` had Retail runs but no current golden (both unconfirmed, so skipped by full sweeps); swept both on build `37` to capture new goldens. Checked in Chromium on a separate `serve --no-worker`: the scenario shows its last comparison (80.5%), `#compare?baseline=1771&candidate=2743` opens and stays (76.9%), no console errors.

## Evidence & References

`db.py` `list_comparisons`; `compare.js` `buildPairItem`, live refresh
