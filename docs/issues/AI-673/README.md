# AI-673: Too heavy in a fight, and every blow refused

**AI Play / Combat** · fixed in code and tests · found on 2026-12-26 in `rt_shara_45`

An enemy's Burden spell made Shara 38 too heavy for half a minute, with eight enemies around her. Who carries too much cannot walk, but can still strike and drop things. The harness refused 55 attacks in a row, "you are over-encumbered", and she lost about 200 health without one blow. It is the only one of 250 sessions with this spell in a fight.

**Fix**, for every character and both drivers:

- An attack is allowed when an enemy stands within 450 units.
- The alert says that dropping things works in a fight too, because the pack stops the clock.
- `rt-play` offers "drop the spare things" first in such a fight, with the seconds until the spell ends. It no longer offers to run.

Not yet seen in the game.

Tests: `tests/test_rt_play_life.py`, `tests/test_play_retreat_chase.py`.
