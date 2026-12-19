# AI-65 · Inventory hid live danger and gradual healing

_Formerly H-255._

**Harness / QA Runner. Fixed locally.**

The automatic retry of `MQ03_guild_01` from the Rending Halls started with one gradual Restore Health potion and no instant heal. At 16.7 health the driver toggled inventory until stall detection stopped the run. [The final inventory](inventory.png) still showed the five-second potion.

At turn 117, `FF0009E3` was alive, hostile and about 157 units away. The menu still supplied a valid actor sample. The [injury assessment](../../../src/vibqa/play/danger.py) discarded it solely because the inventory was open, reporting that the player was out of danger. A gradual potion also suppressed the empty-supply message without telling the driver what it had left.

Replaying the two raw samples from turn 117 with the saved potion definitions now keeps `in_danger` true on both sides of the menu transition. The [inventory advice](../../../src/vibqa/play/belongings.py) reports gradual healing of one point per second for five seconds. Unknown and mixed bottles or incomplete inventory suppress the exclusive claim. See [threat controls](../../../tests/test_play_danger.py) and [stock controls](../../../tests/test_play_belongings.py). No claim of improved survival follows from this observation replay.
