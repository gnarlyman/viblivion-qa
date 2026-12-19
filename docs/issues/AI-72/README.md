# AI-72 · The nearest city gate put a wall in the walk to a dockside shop

_Formerly H-263._

**Harness / QA Runner. Fixed locally on build 135.** Two separate errors affected a journey from Anvil to its docks.

* The exterior path search priced a straight segment off the graph at six times its length. A 5,310-unit line through the wall still beat the 32,706-unit connected walk from the north exit. The survey showed one point near the start. `L5_terra_05` turn 767 used 340 frames, made four plans and [stopped against the gate](blocked.png). Displacement was only 129 units.
* The map selected the first exit using straight distances on each side. The north gate and the harbor gate both lead to the same exterior world. Even after correcting the distance estimate, `L5_terra_06` approached [the wrong gate](nearby.png) at turn 35. The live target was `00006B98`. The survey had selected `00006B97`, 6,391 units away.

## Change and controls

[Land routing](../../../src/vibqa/play/navgrid.py) allows up to 6,000 extra node expansions to reach a nearby destination anchor instead of abandoning a connected path on a long exterior leg. The existing expansion cap still applies. Keep open-water behavior and the fallback when disconnected. From `L5_terra_05_t00740` (`8d610a9b7d`), two controlled walks to that same shop door in `L5_gate_01` [followed the path around the wall](detour.png) with no unsticking on the second walk. Both reached their time limits. This control establishes initial movement only.

[Survey](../../../src/vibqa/play/vision.py) compares paths on both sides of up to eight reciprocal exterior gates for its first result. It considers the next door if the destination is indoors. It retains the regional estimate for onward distances above 24,000 units. These are estimates. The route can still be obstructed. Each crossing into the expected worldspace re-runs the query against the current scene. Only the driver chooses to walk or activate.

From the same unassisted `L5_terra_05_t00791` (`8f8de65418`) as `L5_terra_06`, Terra initially aimed at the near door again. Turn 4 showed `different_door_targeted`, the actual first leg and the matching travel action. In `L5_terra_07` the driver took the path across town, reached [the selected gate](harbor.png) on turn 128, crossed on 129 and received a fresh live shop entrance. The [shop door](shop.png) was targeted at 191. Activation at 192 entered `000308D0` at 100 HP. The shop has multiple entrances. The harbor route ended at `000308DE`, while the north gate control used `0004D80C`.

[Tests](../../../tests/test_play_world.py) reproduce the long wall, two alternative city exits, a historical actor placement inside a second door, mismatched and matched targets, stale options and disconnected graphs. No location or quest IDs select the route.
