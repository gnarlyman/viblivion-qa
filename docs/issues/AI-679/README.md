# AI-679: Chose "heal" again and again where it could not work

**AI Play / Health** · fixed in code and tests · found on 2026-12-26 in `rt_shara_45` and `rt_life_29`

- Shara stood among eight enemies, too heavy to walk, and chose "heal" 24 times in 15 seconds. It was refused each time, because they were too close.
- Mazgra drank the last potion at 28 of 307 health with nobody around. "Heal" said three times that the potion was still at work, and Mazgra walked on through the ruin with 46 health.

**Fix**, for every character:

- `heal` waits for a potion that is still at work when less than half of the health is left and nobody is near: until half is back, at most 30 seconds. If that was not enough, a spell does the rest. Both drivers.
- `rt-play` does not offer "heal" when it would be refused at once or has nothing to do. Close to death it is always offered: one cast is better than none.

Not yet seen in the game.

Tests: `tests/test_play_care.py`, `tests/test_rt_play_life.py`.
