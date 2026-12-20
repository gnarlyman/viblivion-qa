# AI-326: a swim route never counted as stuck, and surveyed doors missed the danger flag

- **Domain:** AI Play Issue (`AI-*`), water handling and danger memory (`src/vibqa/play/session.py`). Follows AI-315, AI-320 and AI-322.
- **Session:** DeepSeek `20261219_172117_f3d7`, build 323, model turns 296-316. Reported by the user ("deepseek stuck in the water again").

## What happened

- `travel` to Fort Strand chose a 53,000-unit route along the coast through water. Fifteen legs each ended `timeout` about 400 units further on, with two `snap_pathgrid` in between.
- `_wedged_in_water` refuses only when the walks stay within 500 units of one spot, so slow swimming never tripped it. DeepSeek fast travelled out in the end (t315).
- The t296 survey listed "Old Wooden Door to Fort Strand" with `ref 0003EC70` and `cell: null`, and no `danger`. `_flag_dangerous_places` read only a row's `cell`, so a door row with only a ref missed the warning about the Marauders that had killed it three times.

## Fix (harness)

- `_wedged_in_water` also refuses a route action when at least 6 of the last 8 model walks were legs that timed out or got stuck while swimming, even if the player moved. The hint says the route runs through water: swim to shore, then survey for a road route or fast travel.
- `_flag_dangerous_places` checks surveyed rows that have a ref and no cell by `world.door_destination`.
- Tests: `test_route_legs_that_keep_timing_out_in_the_water_are_refused_even_while_moving`, `test_a_surveyed_door_into_a_place_that_beat_you_is_flagged`.

## Status

Harness fix in place; live check pending.
