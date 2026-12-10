# ~~H-155: The World-Entry Weather Pin Is Typed Into Retail's Main-Menu Console and Moves Every Shot From Frame 128 On by 191 Frames~~

| Field | Value |
|---|---|
| **ID** | `H-155` |
| **Domain** | Harness / QA Runner & Scripts (weather sync) |
| **Category / Title** | The World-Entry Weather Pin Is Typed Into Retail's Main-Menu Console and Moves Every Shot From Frame 128 On by 191 Frames |
| **Status** | ~~**FIXED (opt-out) — goldens need recapture**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Weather sync injected `fw 00038EEE 1` and `set gamehour to 12` into the main-menu console at frames 128–276 (R#5577 manifest `weather_pin_events`), pushing shots 130→321, 150→341, 160→351 on both engines, so the intended startup and right-after-reset moments were never captured. Fix: `s_startup_main_menu` and `s_main_menu_movie_reset_flash` added to `WEATHER_PIN_OPTOUT_SCENARIOS`; their goldens are now stale (`weather_pin_optout`) and shots return to the index frames ([103…320], [103…150]). Existing build-63 viblivion runs still have the shifted shots; fresh runs are needed. **Verified (2026-12-08):** recaptured R#5784 / R#5785; shots at the index frames. `s_startup_main_menu` V#5791 / V#5793 99.08 twice (only the version label differs). `s_main_menu_movie_reset_flash` V#5788 / V#5794 23.08 twice (H-156).
