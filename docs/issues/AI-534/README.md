# AI-534: No way to a body that floats

**AI Play / Navigation** · fixed, checked with the map of the well

A dead body rises in water. In the Mages Guild Well Vidkun lay near the floor when she arrived (`rt_shara_01`, `rt_shara_02`) and 200 above it
17 seconds later (`rt_shara_03`). No path node counted as near him then, so the route was a straight line into the wall. With a game that
stands still for each decision this never showed.

Fixed: in a flooded room the route goes to the path below a floating goal. On the real map the route is now the one of the walks that worked.

Test: `test_a_route_to_a_floating_body_ends_at_the_path_below_it`.
