# AI-345: travel took the same route off the same cave ledge five times

- **Domain:** AI Play Issue (`AI-*`), navigation (`skills.travel`, `_remember_fall`).
- **Session:** DeepSeek `20261219_213635_4b59`, build 323, Grayrock Cave (`00014986`), t45-t54.

## What happened

- Travel to a Bedroll 1,239 units away planned a 10,734-unit route. The route climbed a loop through the cave to z≈160, then walked off a ledge: z went 119 → -45 → -116 → -204 → -310 over the last steps.
- AI-287's fall check stopped the walk (`fell`). `snap_pathgrid` returned it to its start (z -514).
- The next travel planned the same route and fell at the same place. This happened five times. The hint told the model not to repeat the route, but travel itself had no memory of the drop.

## Fix (harness)

- `skills._remember_fall`: on `fell`, the waypoint the walk left from and the last spot before the drop go into `session.fall_spots[cell]`. Every later `travel` in that cell starts with them in `avoid`, so the route planner leaves those nodes out.
- `FELL_HINT` says travel now plans around the drop.
- Test: `tests/test_play_danger.py::test_a_ledge_walked_off_once_stays_out_of_later_routes`.
