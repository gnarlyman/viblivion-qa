# AI-329: a door on a pathgrid island was approached straight over a rock, forever

- **Domain:** AI Play Issue (`AI-*`), navigation (`src/vibqa/play/navgrid.py` `island_route`, `skills.py` `go_to`).
- **Session:** DeepSeek `20261219_181040_145b`, outside Fallen Rock Cave, build 323, model turns 0-91.

## What happened

- The Wood Door to Fallen Rock Cave (`00015235`) was 469 units away and 45 lower. Every `go_to` and `travel` (t0, t3, t15, t32, t43, t45, t56, t58, t65, t85) ended `stuck` at about (-92592, 23507), facing a rock face (frame `t0273`). Between tries DeepSeek walked, sidestepped and snapped to the grid for 90 turns.
- The planner returned no waypoints: the straight line priced cheapest. The door's nearest pathgrid node belongs to a 12-node island that is not connected to the main exterior grid (342,649 nodes). The island's closest join to the main grid is a 498-unit gap at its south-east end, about 1,300 units from the door and 250 lower.
- `rejoin` (a new first leg away from blocked headings) found nothing, because the main-grid nodes near the player have no graph path to the island.

## Fix (harness)

- `NavGrid.island_route(start, goal)`: if the goal's nearest node is in a component of at most 400 nodes, find the island node with the closest main-grid node (within 1,500 units), route on the main grid to that node, then follow the island's own edges to the goal.
- `go_to` tries it (`_island`) before the plain route once this target has a failed approach (`stuck_targets`).
- Replay on the master file: a 25-waypoint route of 7,215 units down round the rock, across the join, up the island to the door.
- Test: `tests/test_play_navgrid_interior.py::test_a_door_on_a_pathgrid_island_is_entered_by_its_join_to_the_rest`.

## Status

Harness fix in place; live check pending.
