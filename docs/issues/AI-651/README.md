# AI-651: Three minutes of looking for a way to a body in the lava

**AI Play / Navigation** · fixed in code and tests, not yet seen in the game · found on 2026-12-26 in `rt_life_23`

Farwil Indarys died in a fight on a bridge and fell into the lava. Mazgra left the tower again to take his signet ring, and looked for a way down to him for three minutes. The walk only said "no safe route", and searching him was reported as "done".

**Fix:** what lies in lava is out of reach (`lava.sunk`). A look for it says so, a walk to it does not start, and the reason is told to the planner.

**Open:** friends still die in fights (AI-614).

Tests: `tests/test_play_lava.py`.
