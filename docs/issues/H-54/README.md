# ~~H-54: WebUI Compare — A Run With Nothing to Compare Showed No Captures; Old Runs Looked Unrun; "Run Stopped" on Complete Runs~~

| Field | Value |
|---|---|
| **ID** | `H-54` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | WebUI Compare — A Run With Nothing to Compare Showed No Captures; Old Runs Looked Unrun; "Run Stopped" on Complete Runs |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes-2`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

User report: a viblivion-only scenario should still show its captures. Three faults: (1) a scenario with runs but no comparison (`s_hdr_aa_ic_marketplace`, 17 viblivion runs, no Retail) showed only a text placeholder and a runs table; (2) Compare loads only the newest 500 of all runs (2,768 now), so `s_obse_core_runtime` (runs `569`, `849`) showed "No runs yet"; (3) a pair whose runs had different capture schedules (`V#2759` vs `V#2766`, after a script edit) labelled the missing side "run stopped at f1534" though that run took all 7 of its shots. Fix: a **Captures** card for such scenarios shows one run's screenshots (frame stepping with ←/→ and thumbnails, a run picker over Retail and viblivion runs, and a "compare with" picker that opens the normal pair: Retail vs viblivion, or viblivion vs viblivion as build A/B); an apparently unrun scenario asks for its own runs; the missing-shot text says "not in its schedule" unless the run really stopped early, and names the side as Build A/B in build pairs. Checked in Chromium on a separate `serve --no-worker` (Playwright: stepping, run switch, compare-with navigation, `s_walk` Retail pair unchanged; no console errors). Not checked: a Retail-only scenario, as none exists in the DB (same code path, engine label from the run). Follow-up (user report: the page resized while an image loaded and lost the scroll position): the card redrew itself per frame, so the new image started at height 0. Now it swaps the image in place after preloading it, the stage keeps the image's aspect ratio, and a run switch holds the card's height until the new image loads. Measured with full-size images slowed to 1.5 s: page height went 1867 -> 1359 px on every change before, constant 1866 px after; scroll position unchanged.

## Evidence & References

`compare.js` `loadSoloCaptures`, `missingShotInfo`
