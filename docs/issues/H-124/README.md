# ~~H-124: `s_moveto_offset_placement_z`: View Shots Fell Between Each `player.moveto` and Its `fw`~~

| Field | Value |
|---|---|
| **ID** | `H-124` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_moveto_offset_placement_z`: View Shots Fell Between Each `player.moveto` and Its `fw` |
| **Status** | ~~**FIXED (scenario script) in `41fd82c`**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Reported by the user (lighting and weather out of sync). Every player `moveto` calls `PositionPlayer(..., abResetWeather=1)` → `Sky::ResetWeather()` (TESScriptFunctions.cpp:386, PlayerCharacter.cpp:10588). That clears the `fw ... 1` override and re-rolls the weather, which comes out differently on each engine (random draws, H-121). All four view shots fell between a moveto and the script's `fw`. A bad roll's dim or foggy look also lingers for at least about 230 frames after a late `fw`, which is why Retail still looked foggy after the pins. The notice-only-on-viblivion was a shot about 350 frames after the cross-world load. Fix: `fw 00038EEE 1` 40 frames after each moveto (200 after the cross-world hop), and the view shot 200 frames after the console closes. Before: R#3200 vs V#4147, 79.64 / visual 63.90 / state 93.41. After: R#4282 vs V#4290 and V#4293, **90.56 / 88.21 / 89.87** on both passes (12/12 shots byte-identical). The state drop is G-54 itself: post-moveto placement drift up to 7.17 u at the m120y/p120y placements, and the horse's pose differs.
