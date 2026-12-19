# AI-56 · Indoor walking skipped short links around a stair landing

_Formerly H-246._

**Harness / QA Runner. Fixed locally on build 135.**

The Cheydinhal Fighters Guild has a path up the stairs, around a corner and back along the upstairs hallway. Two consecutive points are just 68 units apart. A 120-unit arrival radius let the walker skip the turn while still on the stairs. In `FG_mine_03` the driver spent dozens of decisions trying to get upstairs. It eventually made it by steering manually.

[Indoor walking](../../../src/vibqa/play/skills.py) now limits arrival tolerance to half the next link length, with a 40-unit allowance for a walking step. When already beyond a turn, the walker can skip it if the next point is closer than both the current point and the link length. Outdoor tolerance and the guard against changing floors early are unchanged.

## Matched control

Both scripted runs loaded `FG_mine_03_t01073` (`a2cb75bd6d`), stayed in sneak and issued the same five approaches to the same living actor upstairs. Neither interacted with him.

* `FG_stairs_01` turned early at (1614, 2154, 6842), [slid back down](before.png) and timed out five times. It ended on the lower floor at z 6647.
* `FG_stairs_02` passed (1670, 2252, 6867) and [reached the upper door](after.png). The second approach [targeted the actor](arrived.png) at turn 66. All three remaining approaches retained that target.

These were bounded walking controls. Both ended at their decision limits with the contract still unpaid. The [short-link test](../../../tests/test_play_passage.py) also reproduces the premature turn without a game.
