# ~~H-160: `s_menus_tour` Scores viblivion's Added Options as Differences~~

| Field | Value |
|---|---|
| **ID** | `H-160` |
| **Domain** | Harness / QA Comparator (exemptions); Non-Issue (game: intentional UI) |
| **Category / Title** | `s_menus_tour` Scores viblivion's Added Options as Differences |
| **Status** | ~~**FIXED (QA)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

f3648 31.56: the Controls page has Controller Sensitivity and a larger panel; f3422 89.52: the Video page has Resolution Scale, UI Scale, Window Mode, VSync, Frame Limit and Show FPS. Intentional viblivion features. Fix: `INTENTIONAL_UI` exemptions in `scenarios/exemptions.json` (rects estimated; check in the WebUI); estimated visual 94.36 → 99.2, headline ≈ 97.18 → 99.6. Side note: `hud_match_pct` scores the fixed HUD rectangles even while a menu hides the HUD, so the fists count as HUD (f3077 HUD 89.3). **Fixed (2026-12-08):** two `INTENTIONAL_UI` exemptions (`menus_tour_video_options_f03422`, `menus_tour_controls_page_f03648`), each sized from the measured diff box. f3648 needs `allow_hud_override`, because its panel covers the fixed HUD rectangles (without it the shot reaches only 83.19). 97.18 → 99.62 / 99.62 (R#5542 vs V#5826, V#5840, re-scored). Same side issue as before: a menu page that hides the HUD still has its fixed HUD rectangles scored.
