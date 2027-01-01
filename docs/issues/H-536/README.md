**Classification:** Harness / QA issue (tests only)

Since #481 (H-535), six browser tests fail on clean `main`, every time, also when run alone:

- `tests/test_ai_overview.py`: `test_start_form_pins_checkpoint_and_sends_explicit_limits`, `test_start_form_offers_deepseek_models_images_and_effort`, `test_preview_identity_and_first_frame`, `test_vitals_update_between_turns_in_both_views`, `test_driver_level_and_location_display`
- `tests/test_compare_view.py::test_compare_follows_new_results_for_the_selected_scenario`

Error: `Page.evaluate: TypeError: Failed to fetch dynamically imported module: http://qa/views/ai.js` (or `compare.js`).

**Likely cause, from reading the code:** `static/api.js` line 3 now imports `./perf_telemetry.js`. These tests serve only `/views/*.js` and `/api.js` from their fake site, so the import fails. Serving `perf_telemetry.js` too in those tests should fix it. Not tried.

The live WebUI serves the whole folder and is not affected by this.

## Resolution (2027-01-01, PR #484, `c775ef34`)

Updated mocked `http://qa/` static JS routing in `tests/test_ai_overview.py` (shared `_route_static_js` helper across all 5 tests) and `tests/test_compare_view.py` to serve `http://qa/**/*.js` via `urlsplit(r.request.url).path.lstrip("/")` (matching `tests/test_ops_chat_ui.py` and `tests/test_ops_documents.py`).

- Merged [PR #484](https://github.com/gnarlyman/viblivion-qa/pull/484) (`c775ef3438bbad9bcfb92d2ba6a57a5c622b99fe`); tests only, no `src/` or `service/` changes so live `:8770` runtime unchanged.
- `ruff check src tests`: passed (8 pre-existing lint issues in unrelated `tools/nitime121_exhaustive_suite.py` left untouched).
- `pytest -q` (11 WebUI/Playwright files including `test_ai_overview.py` and `test_compare_view.py`): `72 passed, 1 warning in 48.38s`.
