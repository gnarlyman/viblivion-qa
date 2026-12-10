# H-156: `s_main_menu_movie_reset_flash` Cannot Be Compared With Retail (Viblivion-Only INI Overrides)

| Field | Value |
|---|---|
| **ID** | `H-156` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_main_menu_movie_reset_flash` Cannot Be Compared With Retail (Viblivion-Only INI Overrides) |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

The scenario's `viblivion_ini_overrides` (windowed, native resolution, `Map loop.bik`, `WindowMode 1`) apply to viblivion only, so Retail captures 640×480 against viblivion's 1904×1041 / 1920×1080 and every shot hits `size_mismatch` (visual 0). Retail never sees the movie or the reset. Proposal: an index flag such as `retail_comparable: false` that the sweep reports as N/A; judge this scenario with `compare-builds` (e.g. build 63 vs build 71). The game bug it targets is G-79.
