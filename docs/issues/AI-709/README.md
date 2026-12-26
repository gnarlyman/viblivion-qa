# AI-709: One "get away" move for each enemy

**AI Play / Fights** · fixed in code and tests · found on 2026-12-26 in `rt_life_45`

Mazgra stood against Mankar Camoran, his two children and an atronach. For 35 seconds the fast model chose to get away, 25 times in all, first from one and then from the next. Each time the blows of the others ended it within a second. Potions kept Mazgra alive.

**Cause:** the list held one "Get away from ..." for each enemy. A move that has failed is not offered again for a while, but the next name was a new move.

**Measured** in the last 45 sessions: with two or more enemies near, 93 such moves were chosen, and 69 of them ended in "danger".

**Fix**, for every character that plays with `rt-play`: there is one such move at most, for the nearest enemy. If the fight rules offer a retreat that they have weighed, only that one is offered.

**Open:** not yet seen in the game.

Test: `tests/test_rt_play_life.py`.
