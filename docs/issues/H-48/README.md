# ~~H-48: WebUI — Clicking a Tab Showed the Board Again~~

| Field | Value |
|---|---|
| **ID** | `H-48` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | WebUI — Clicking a Tab Showed the Board Again |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Reported as "clicking tabs always takes me to Board". Cause: every view awaits its API calls and then writes `root.innerHTML` into the shared `#app` element ([app.js](../../../src/vibqa/web/static/app.js) `renderCurrent`), with no check that the user is still on that tab. A Board render still waiting on `/api/comparisons` overwrote whichever tab the user had opened since, while the nav highlighted the new tab. It showed up because the user's server (started 2026-12-07 15:03, before the `H-45` hash cache) took `23.5 s` for `/api/overview` and `23.1 s` for `/api/comparisons?limit=500`; the same endpoints take `0.8 s` / `1.0 s` on a server running current code. Now each tab visit renders into its own `div.view-root` (`display: contents`, so layout is unchanged); a late render of a tab the user left writes into a detached element, and its errors are not shown.

## Evidence & References

Playwright repro (Board response held `6 s`, Builds clicked meanwhile): committed `app.js` -> nav `builds`, page `Board`; fixed -> nav `builds`, page `Builds`; `tools/ui_check.py` on all `9` routes, no console errors, screenshots checked
