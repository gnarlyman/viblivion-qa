# AI-672: Two doors in a tower that have each other's place

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_shara_45`

In The Claw Monolith two doors stand 1,000 units apart, `0004E5D5` and `0004E5BE`. In the game's data each has the spot of the other one as the place where one comes out. The harness takes that spot for the place to stand at a door. So Shara was sent to the wrong door each time.

Nine doors in the game have their spot far from themselves. In four pairs the two have each other's: the one above, `00084A16`/`00084A17`, `00030FA1`/`00030FA7` and `000475CF`/`000475D2`. The ninth is the Great Gate `00045FF6`.

**Fix**, for every character and both drivers: a door whose spot is more than 500 units away is used from the nearest such spot within reach of it, or from 250 units before it. Where one lands behind it stays as the data says.

Tests: `tests/test_play_world.py`.
