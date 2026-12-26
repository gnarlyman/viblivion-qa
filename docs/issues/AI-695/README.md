# AI-695: Told that 15 hours had passed when it was four

**AI Play / Waiting** · fixed in code and tests · found on 2026-12-26 in `rt_shara_47`

Shara asked to wait until noon. The game cut the wait short after four hours, at two in the morning. The result said "waited, 15 hours".

**Fix**, for every character: `wait_hour` reads the clock afterwards. If the wait was cut short and no enemy is near, it waits for the rest, up to three times in all. If that does not help, the result says `cut_short`, with the hours that passed and those that are left.

Not yet seen in the game.

Test: `tests/test_play_shop.py`.
