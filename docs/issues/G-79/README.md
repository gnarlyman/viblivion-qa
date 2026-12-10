# ~~G-79: Main-Menu Background Goes Black After a Device Reset (`WindowMode 1`) and Stays Black~~

| Field | Value |
|---|---|
| **ID** | `G-79` |
| **Domain** | Game Issue (`viblivion`) — Rendering / Vulkan |
| **Category / Title** | Main-Menu Background Goes Black After a Device Reset (`WindowMode 1`) and Stays Black |
| **Status** | ~~**MERGED ON `main` (PR #80 (`5d77ac3`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

After the `WindowMode 1` reset on the main menu, the `Map loop.bik` background is black from f114 through f341, the last shot (mean brightness 1.5–2.9 / 255; viblivion f00116 and f00341 inspected: logo and buttons on black). Build 63 V#5646 / V#5716 and release v0.0.4 V#4297 do this; PR #80's build 71 (V#4966) keeps the background (brightness ~150, f114–f150). Persistent, not a brief flash, at least to f341. Standalone repro: `SMainMenuMovie=Map loop.bik`, `bFull Screen=0`, `bNativeResolution=1`, then `WindowMode 1` in the main-menu console. Not measured by the Retail comparison (H-156). **2026-12-08:** `compare-builds 63 71` on `s_main_menu_movie_reset_flash` (V#5794 vs V#5795): before the reset both are ~153 mean brightness (f103/f108); after it build 63 is black at every shot f114–f150 (2.5–2.8), build 71 keeps the background (150.1; f114 and f150 inspected). The earlier "through f341" came from the H-155 frame shift. Unconfirmed: after the reset on build 71 the movie changes very little (mean frame diff 0.15 over 36 frames vs 0.80 over 5 before), so it may be paused or slowed. `compare-builds` shows +0.00 pp vs Retail here because Retail can't score this scenario (H-156); only the direct A-vs-B result (43.45%) shows the change.

## Co-Located Visual Assets

![G-79 — main_menu_movie_before_vs_after.png](main_menu_movie_before_vs_after.png)
![G-79 — main_menu_movie_filmstrip_comparison.png](main_menu_movie_filmstrip_comparison.png)
