# AI-331: avoiding a stuck waypoint broke a cave's only route

- **Domain:** AI Play Issue (`AI-*`), navigation (`skills.py` walkers, `navgrid.py` `splits`).
- **Session:** Haiku `20261219_184005_e2e8`, build 323, Sideways Cave (`0x000C59DF`), go_to/travel to the Wood Door to City Isle (`000C5A07`), turns 17-69.

## What happened

- go_to aims at the door's landing (3401, 2484, 7180), not the door. On the master file the grid route from (1946, 1239, 6400) to the landing exists: 20 waypoints, nodes 22, 21, 20, 19, 18 ... up the cave. So the grid does run through, and [AI-330](../AI-330/README.md)'s "goal past the grid's end" was not the cause.
- That part of the grid is one chain. Turn 60 (seq 857-880): the player walked to (2107-2123, 1280-1317, z 6455) and stalled below node 20 (2132, 1317, z 6492), at a rock lip (frame `t0868`).
- On a stall the walker put the waypoint ahead (node 20) on its avoid list. Replays: with node 20 left out, the route from (2113, 1294, 6455) is empty, so the walker headed straight at the landing (yaw 0.83 rad, seq 866-872) into the rock.
- The unstuck ladder's jump lifted it to z 6531 (seq 873). Node 19 was later avoided as well, so it aimed at node 18 (yaw 0.47) and stopped at (2152, 1392, 6508) against boulders (frame `t0880`). Eleven attempts over three sessions ended there.

## Fix (harness)

- `NavGrid.splits(point, toward)`: true when leaving out the nodes round `point` cuts their neighbours into separate parts.
- `_avoid_waypoint` (used by go_to, the marker walker and the route walker): leaves the stuck waypoint out of the next plan only when the grid has another way round it. Otherwise the route stays and the unstuck ladder retries the same leg, with its jump.
- Replay: `splits` is true for nodes 20 and 19 of Sideways Cave. In a 400-node sample of the Tamriel grid it was true for 21.
- Test: `tests/test_play_navgrid_interior.py::test_a_stuck_waypoint_the_route_cannot_do_without_is_not_avoided`.

## Live check

- Haiku `20261219_191454_6c7a` (both fixes): after five `same_blocked_route` refusals (t15-t27) and two timeouts, travel `arrived` at the Wood Door at t34; activate at t35 changed cell to the exterior `0x00005E7C`. Three earlier sessions never left the cave.
