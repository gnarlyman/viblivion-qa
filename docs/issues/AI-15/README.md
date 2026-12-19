# AI-15 Disconnected interior levels sent the driver back through the entrance

_Formerly H-204._

**Harness / QA Runner. Fixed locally for the observed route on build 135, game revision 5a9f1a0.**

`NG_reference_01` entered Imperial Subterrane on turn 79. Turn 81 tried to reach Baurus and stopped against the wall, 1,649 units away. Turn 85 returned to Natural Caverns. The driver later treated an ordinary gate as the exit. The branch was stopped after 105 decisions ($1.703354). A separate loss of route context in `NG_guide_04` produced three invalid requests after combat. A survey now refreshes in the same area, and expires on area change.

![Blocked approach before the change](blocked.png)

The interior pathgrid has 297 points. The entrance, landing and target are on separate components of 23, 28 and 236 points. Without a connected path the old walker aimed straight at the actor. For New Game only, try a short downward crossing between nearby unconnected indoor paths. Each candidate is directional, bounded by height and horizontal distance, and costs extra. Keep the stored graph intact. Static points cannot prove a ledge clear of collision or a fall safe. Inspect live positions, health and interruptions.

From the unassisted entrance save `NG_reference_01_t01262`, the external probes `NG_route_probe01` and `NG_route_probe02` crossed the first and then both gaps. In the independent Sonnet continuation `NG_reference_02`, turns 1 and 2 reduced distance to Baurus to 716 then 438, despite the individual walking time limits. Turn 4 reached him at distance 52 and 80 health. The actor was alive and under the crosshair. These runs did not involve scripted coordinates in the walker.

![The landing after both drops](landed.png)
![Baurus under the crosshair](baurus.png)

Keep the last five areas, mark return paths and distinguish local gates from load doors. Intentional backtracking stays available. A `path to <name>` survey can preview the route and inferred drops. `test_play_vision.py` checks disconnected floors, no reverse climb, real connected alternatives, blocked landings, excessive drops and retained return doors.
