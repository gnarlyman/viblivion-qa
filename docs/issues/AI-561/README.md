# AI-561: In Oblivion, a search led back to Tamriel

**AI Play** · fixed, seen working in `rt_shara_09`

`rt_shara_08` stood in the plane behind the Bruma gate and looked for "Sigil Stone" three times without setting off. The first hit was a stone in Tamriel, back
through the gate. The one in the tower before her, the Fury Spike, came second. With several stones to choose from she did not walk to any.

- The search now puts what is in the same land first. The game data tells which places hang together without an Oblivion Gate: Tamriel with all its rooms, and each
  plane with its towers.
- When she asks for something by name, its namesakes behind a gate do not count while there is one on this side.
- A namesake no way leads to did not drop out either. The check looked for a mark that these rows never carry.

Tests: `tests/test_play_world.py`, `tests/test_play_onward.py`.
