# AI-665: Every second healing cast was lost

**AI Play / Magic** · fixed in code and tests · found on 2026-12-26 in `rt_life_28`

Mazgra had 130 health missing and two Skeleton Heroes behind her. She cast, gained 7, cast again and gained nothing, over and over. After the third lost cast the heal ended with "no gain", the plan counted it as failed, and she left Miscarcand.

**Cause:** the next cast was pressed while the arm was still in the last one, and the game drops such a key. In 51 recorded sessions 151 of 162 casts pressed then were lost, and 11 of 353 pressed at rest. [AI-591](../AI-591/README.md) had assumed that a key held for half a second lasts until the cast is over. It takes 1.8 seconds.

**Fix**

- Every healing cast waits until the arm is free, and looks for enemies meanwhile.
- A heal that did some good and then failed says "partial", not "no gain".
- In `rt-play` a heal that helped in part, or that an enemy ended, no longer counts as a failed step, so it does not cost a new plan.

Tests: `tests/test_play_care.py` (`test_the_next_cast_waits_until_the_last_one_is_over` and the two after it).
