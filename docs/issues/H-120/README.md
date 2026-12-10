# ~~H-120: Instrumented Trace Build Was the Implicit Default Build~~

| Field | Value |
|---|---|
| **ID** | `H-120` |
| **Domain** | Harness / QA Runner & Scripts / WebUI |
| **Category / Title** | Instrumented Trace Build Was the Implicit Default Build |
| **Status** | ~~**FIXED (harness)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

With no `--build-id` (CLI) or the WebUI's default "Latest ready" build choice (Queue / Compare launch bars), `_pick_viblivion_build` took the newest `ready` viblivion build, which was the instrumented G-67 trace build #55 (`g67-trace-16ea3e9-INSTRUMENTED-no-sweeps`); the WebUI also labelled that default as #55. Any run launched that way would have measured an instrumented exe. Found while checking the WebUI perf screenshots. Fix: `is_default_build()` in `viblivion_runner.py` skips builds whose label contains `INSTRUMENTED` for the implicit default (explicit `build_id` still works), and `runSettingsHtml` in `static/api.js` labels the same build. Test: `tests/test_default_build.py`. Checked: only runs V#3546/3547/3552/3553 (the intended G-67 probes) used #55, so no sweep or score is affected.
