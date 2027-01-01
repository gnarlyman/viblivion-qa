**Classification:** Harness / QA issue (tests only)

Since #481 (H-535), six browser tests fail on clean `main`, every time, also when run alone:

- `tests/test_ai_overview.py`: `test_start_form_pins_checkpoint_and_sends_explicit_limits`, `test_start_form_offers_deepseek_models_images_and_effort`, `test_preview_identity_and_first_frame`, `test_vitals_update_between_turns_in_both_views`, `test_driver_level_and_location_display`
- `tests/test_compare_view.py::test_compare_follows_new_results_for_the_selected_scenario`

Error: `Page.evaluate: TypeError: Failed to fetch dynamically imported module: http://qa/views/ai.js` (or `compare.js`).

**Likely cause, from reading the code:** `static/api.js` line 3 now imports `./perf_telemetry.js`. These tests serve only `/views/*.js` and `/api.js` from their fake site, so the import fails. Serving `perf_telemetry.js` too in those tests should fix it. Not tried.

The live WebUI serves the whole folder and is not affected by this.
