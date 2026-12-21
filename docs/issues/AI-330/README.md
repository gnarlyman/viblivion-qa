# AI-330: stuck in Sideways Cave, and the map's quest tab looked like the journal

- **Domain:** AI Play Issue (`AI-*`), menus (`src/vibqa/play/v3.py` `menu_of`) and navigation (`navgrid.py` `tail_route`).
- **Sessions:** Haiku `20261219_172117_e542`, `20261219_175705_9aa1`, `20261219_182452_d6c1`, build 323. None made a save in the cave, so each restart lost its progress.

## What happened

- The cave's exit, the Wood Door to City Isle (`000C5A07`), is about 1,650 units from the stuck spot and 780 higher. In d6c1, travel and go_to stopped `stuck` or `same_blocked_route` at about (2155, 1393, 6511) eleven times (t4-t63); the frame (`t0481`) shows boulders. Pathgrid edges there climb about 106 units over 155 (34 degrees). The Stone Door to Hidden Lake route timed out further back.
- At t71 Haiku pressed `map` to fast travel out. The map menu opened on the quest tab: its text was quest entries, and the options listed `World map tab`. Haiku said "The journal is open" and closed it at t72.

## Fix (harness)

- `menu_of`: on the map menu without the world map showing, add a `hint`: this is the map, select the World map tab first, then send fast_travel.
- Test: `test_the_map_menu_on_another_tab_says_to_pick_the_world_map_tab`.

## Why the route failed

- **Correction:** go_to routes to the door's landing, and the grid does reach it (20 waypoints). The real cause was avoiding a chain node after a stall: see [AI-331](../AI-331/README.md). The tail route below stays as a fallback.

- Sideways Cave's pathgrid has 185 nodes in two components (67 and 118). The stuck spot and the node nearest the exit are in the same component, so the grid does run up through the cave.
- It ends 536 units short of the exit door. The planner joins a goal to the grid only within its anchor radius, so it could not, and returned the goal alone: one straight 1,665-unit line, 783 units up (25 degrees), through the rock. Every attempt ended at the first boulders on that line.

## Fix 2 (harness)

- `NavGrid.tail_route(start, goal)`: route on the grid to the node nearest the goal (within 900 units), then straight to the goal.
- `go_to` uses it, after a failed approach to the target, when the island route is empty and the plain route is a bare straight line.
- Replay on the master file: 19 grid waypoints from (2132, 1317, 6492) up to (3387, 2042, 7182), then 525 units straight to the door.
- Test: `tests/test_play_navgrid_interior.py::test_a_goal_past_the_end_of_the_grid_is_reached_along_it_then_straight`.
