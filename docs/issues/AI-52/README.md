# AI-52 · City exits and travel to undiscovered locations

_Formerly H-242._

**Harness / QA Runner and QA Shim. Fixed locally on build 135.** No game defect claimed.

In `FG_mine_01` turn 626, the eight results of `survey exit` in Cheydinhal were buildings and a well. Neither city door appeared. At turns 621 and 631 the map tool clicked Desolate Mine but the character stayed in town. The driver eventually found the western door through a destination search.

The world map accepts pointer input on two kinds of named places. The stock menu uses `user6` to pick a row in the icon sheet. For the same location the QA controls showed the following.

| Control | Verified source node | Map observation |
| --- | --- | --- |
| `FG_map_control_01` | `FG_mine_01_t00611` | Row 1. [The game refuses the trip](undiscovered.png). |
| `FG_map_control_02` | `FG_mine_01_t01397` | Row 2 [after walking to the mine](discovered.png). The character is indoors, where travel itself can still be denied. |
| `FG_map_route_01` | `FG_mine_01_t00611` | Turn 3 returns `visit_on_foot` with zero inputs. The [suggested intermediate stop opens a confirmation](confirmation.png). |

These short fixed-input controls ended at their turn limits. They cannot count as autonomous completions. The separate `play_map` DLL was built from the QA shim without replacing the default DLL.

## Verification in autonomous play

`FG_mine_02` started from the same city node. The exit list included both city doors before the buildings. Terra chose the western door and [left town](outside.png) at turn 125. Turn 130 found the mine listed for discovery only. From outside, the estimate was 19,626 units on foot or 17,999 from Black Waterside Stables. Terra [selected the stables](choice.png) on turn 132 and confirmed on turn 134. Position changed from (114441, 91859) to (112352, 92083) and the [arrival notice](arrival.png) names the stables. It then surveyed the original destination.

Distances use straight segments within a worldspace and actual linked exterior doors between worldspaces. Terrain, locked gates and hazards can lengthen the route. The planner only considers unique eligible names from the live map with a unique master placement. Missing icon state stays unknown. Older shims cannot suggest a verified stop. Exact matches to quest arrows and player markers are excluded.

See [world map tests](../../../tests/test_play_world_map.py) and [city exits](../../../tests/test_play_world.py). Controls include a nearer undiscovered point, a closer current position, unrelated coordinate spaces, two different exits and unavailable state.
