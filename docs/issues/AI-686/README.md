# AI-686: "Arrived" under the thing she was looking for

**AI Play / Navigation** · fixed, seen working in `rt_life_36` · found on 2026-12-26 in `rt_life_34`

The switch of the War Gate is at the top of a tower. Mazgra stood on the ground floor right below it, was told that she had arrived, and looked for it there.

**Fix**, for every character: indoors a walk has arrived only when the thing is also within reach in height. Otherwise the way up is searched.

A save made while she was falling could not be loaded for play: the first look found her up to 1,500 units lower than the save. That is accepted now when she fell straight down.

Tests: `tests/test_play_lifts.py`, `tests/test_play_checkpoints.py`.
