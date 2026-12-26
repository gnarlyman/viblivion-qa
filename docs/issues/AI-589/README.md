# AI-589: She went to a locked drawer six times in ten seconds

**AI Play** · fixed, seen in the game (`rt_life_08`) · seen in `rt_life_07`

Falcar's drawers hold the Black Soul Gem that the Cheydinhal Recommendation waits for. She tried the lock twice, kept her other lockpicks, and the session ended as stalled.

**Causes**

- The rule for ordinary chests saves lockpicks. It also counted for the one chest a quest needs.
- The search ended with "done", so the step counted as carried out.
- After "take it" the same trip began again from where she stood.

**Fix**

- What a quest waits for is worth every lockpick she has.
- A named chest that stays shut ends with "locked", the odds, the lockpicks left and who has the key.
- Its quest is left alone until she has more lockpicks, more Security or the key, and the planner is told so.
- A key she carries is used for chests too.
- After "take it" the trip is over, with or without the thing.

Tests: `tests/test_play_locks.py`, `tests/test_play_loot.py`, `tests/test_play_onward.py`, `tests/test_rt_play_life.py`.
