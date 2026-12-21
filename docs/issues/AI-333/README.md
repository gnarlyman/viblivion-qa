# AI-333: the unstuck ladder ran out before the cave's second lip

- **Domain:** AI Play Issue (`AI-*`), navigation (`skills.py` `go_to`, `travel`, `_fresh_ladder`).
- **Session:** Haiku `20261219_185847_fe33`, build 323, Sideways Cave (`0x000C59DF`), after the [AI-331](../AI-331/README.md) fix.

## What happened

- The route to the exit held after AI-331. Every attempt still ended at (2123, 1277, 6453), below the rock lip under node 20 (z 6492): t46, t56, t72 and others.
- Turn 72 (seq 1323-1350): the unstuck ladder ran at a first lip near (1920, 1200, 6342). Its jump step lifted the player to z 6413 (seq 1341). The walk went on four waypoints to (2106, 1305), stalled at the second lip, and ended `stuck` after three steps: `rung` was already at the ladder's end and nothing reset it.
- In `e2e8` (before AI-331) the same jump got over this second lip (z 6455 to 6531, seq 873).

## Fix (harness)

- Both walkers record where each ladder rung ran. A waypoint reached more than 150 units (`LADDER_RESET`) from the last of those gives the ladder back (`_fresh_ladder`).
- Test: `tests/test_play_navgrid_interior.py::test_the_unstuck_ladder_is_given_back_at_a_waypoint_well_past_its_last_use`.

## Live check

- Haiku `20261219_191454_6c7a` (both fixes): after five `same_blocked_route` refusals (t15-t27) and two timeouts, travel `arrived` at the Wood Door at t34; activate at t35 changed cell to the exterior `0x00005E7C`. Three earlier sessions never left the cave.
