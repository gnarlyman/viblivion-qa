# AI-246 · Map possible trade goods through saved faction membership

_Formerly H-441._

**Harness / QA Runner & Scripts.** During a healing shortage the self-directed job search overlooked loose valuables available to a member of a guild. The character in `L5_terra_138_t00475` had 23 gold and no healing potions.

The `trade goods` survey uses the ordinary local and connected-cell search. It returns up to three nonscripted, unenchanted miscellaneous items worth at least 20 base gold with positive evidence of faction access. Previously tried or warned references are excluded. Base value is only an estimate. The driver still has to approach, check live pickup permission, find a buyer and check a real offer. The self-directed transfer guard requires a matching live target with an explicit clear crime flag. Static matches cannot authorize a pickup.

**Controls.** The new tests in `test_play_world.py` and `test_play_belongings.py` failed before the change. They cover filtering and pickup validation. Replaying the first search from `L5_terra_137` identified `000BF005` on a character with the required rank in `00022296`. Removing the saved ranks removed this lead.

**Build 135.** Starting from the same parent, `L5_terra_141` continued to pursue the castle case. With the new lead, `L5_terra_142` chose to inspect guild goods on decision 0, entered the guild on 17 and requested the survey on 18. After approaching the diamond on 19, decision 20 targeted [a hard-locked display case](case.png), `0001C7AE`. The next input consulted the guide. It returned to this obstacle later. The save still held 23 gold. This demonstrates discovery and a remaining limitation in remembering access barriers. It does not demonstrate that the item can be taken or sold.
