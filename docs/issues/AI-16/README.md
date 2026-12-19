# AI-16 Indoor navigation walked away from a nearby load door

_Formerly H-205._

**Harness / QA Runner. Fixed locally on build 135, game revision 5a9f1a0.**

In `NG_reference_02`, model turn 44, Sonnet chose the correct door to The Sanctum. The player began 310 horizontal units away. The door reference sat 158 units above the player's feet. Planning to that reference sent the walker to another level. It timed out about 2,286 units away. The following attempts hit a wall.

![End of the failed approach, physical turn 469](detour.png)

The paired door's return position was on the walkable floor, just 12 units above the player. Use that position for both the route preview and approach, indoors as well as outside. For a nearby landing on the same floor, try a direct approach before taking a large detour. Replanning remains available if obstructed. Aim at the live reference and let the driver decide whether to activate it. The walker has no condition on the quest, location or identity of the party.

**Repeat from the saved turn.** Both branches loaded `NG_reference_02_t00458`. The prescribed `NG_door_probe01` reached the door and entered the next cell. The judge rejected this external control. Separately, Sonnet in `NG_reference_03` chose the same door itself, reached it on turn 0, activated it on turn 1 and saved beside the party on turn 2 at 80 HP. This demonstrates recovery at the original failure point. A continuous escape requires separate evidence.

![Sonnet has the door under the crosshair, turn 0](door.png)

![New checkpoint beside the party in The Sanctum, turn 2](party.png)

`tests/test_play_travel.py` exercises a synthetic elevated door with and without a paired landing. `tests/test_play_vision.py` checks the corresponding preview. The original failure was in harness navigation. No Retail or port behavior is inferred.
