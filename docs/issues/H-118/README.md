# ~~H-118: A Bare `moveto` on a Selected Ref Is Treated as a Player Teleport~~

| Field | Value |
|---|---|
| **ID** | `H-118` |
| **Domain** | Harness / QA Runner (weather sync) |
| **Category / Title** | A Bare `moveto` on a Selected Ref Is Treated as a Player Teleport |
| **Status** | ~~**FIXED (QA Runner)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Found while fixing `s_render_material_decal_zoo_locked`: weather sync treats a bare `moveto player …` (typed with a creature selected) as a player teleport. It injects `fw` and a 130-frame shift, and `test_weather_sync` failed until the script used the ref-prefixed form (`00066A0E.moveto player 60 28 0`). Fix: only treat `player.moveto` / `coc` / `cow` / a `moveto` with no selected ref as a player teleport. Workaround: use the ref-prefixed form. **Fix (2026-12-08):** `weather_sync._is_player_teleport` treats `coc` / `coe` / `cow` / `player.moveto` as player teleports as before. A bare `moveto` counts only when no `prid` came before it, or when the last `prid` picked the player. Used for the post-teleport pin and the open-console check. Test: `test_bare_moveto_on_a_selected_ref_is_not_a_player_teleport`. Recomputing the injected script for every indexed scenario, old vs new rule, shows only `s_wave3_underwater_stealth_mounted` changes (its `prid 0004e28f` + `moveto player 110 0 0` at 6216 no longer gets a post-teleport weather pin). New Retail golden; 88.86 / 88.87 on build 53 (was 88.84).
