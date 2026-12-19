# AI-70 · A swinging door pushed the walker away from its route

_Formerly H-261._

**Harness / QA Runner. Fixed locally on build 135.**

In `L5_terra_04` the driver requested the correct downstairs exit. At turn 400 the walker activated a local door and moved from (-313, 26, 66) to (-221, -24, 66). It resumed toward the next waypoint [against the frame](frame.png). Turn 465 repeated this pattern. We stopped the loop. Reloading can change the approach. `L5_terra_05` reached the exit on a clearer route.

[Passage handling](../../../src/vibqa/play/passage.py) compares displacement during a delivered activation with the walk direction. A substantial sideways push without forward progress can leave the door between the character and the route. The [walker](../../../src/vibqa/play/skills.py) tries two bounded movements to step clear and line up again. The checks for threats, damage and triggers remain active. [Tests](../../../tests/test_play_passage.py) cover slight displacement, forward motion, changed floors and cells, missing position and blocked realignment.

## Controls

From `L5_terra_04_t00239` (`f594d4b48e`) each probe spoke to Arvena, used the adjacent door and made five requests for the exterior door. These fixed-input checks ended at their decision limits without campaign credit.

* `L5_exit_06` disabled `passage.realign` in that process only. After three timeouts it reported `stuck` and then `same_blocked_route`. It [remained upstairs](blocked.png) at height 66.
* `L5_exit_05` and `L5_exit_07` still timed out twice. On the third request the door pushed the walker sideways. Recovery came within 146 units of a fire and paused. The next request resumed, reached the stairs and descended to height -201. The [first test](first.png) targeted `0003093F` at turn 176 and the [repeat](repeat.png) did so at turn 175. Both retained 100 health. The test covers reaching that exit.
