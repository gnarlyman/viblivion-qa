# AI-696: Two fighters on two sides of a bridge

**AI Play / Combat** · fixed in code and tests · found on 2026-12-26 in `rt_life_41`

In Camoran's Paradise Mazgra and Kathutet ran against the two sides of a low bridge, 302 units apart and in sight of each other. That went on for 40 seconds, three times over, until the fight was given up as "stuck".

**Cause:** in a fight she followed only the paths of the game. They led straight through the bridge, and the map of solid things was never asked.

**Fix**, for every character: held up for a third of a second, she looks for a way round on that map (up to 2,500 units, no jump, and no drop that she can't come back up). She keeps to it until the foe has moved 150 units, and looks again at most every two seconds. For the spot in question it finds the way over the end of the bridge in 0.1 seconds.

Tests: `tests/test_play_solid.py`, `tests/test_duel_chase.py`.
